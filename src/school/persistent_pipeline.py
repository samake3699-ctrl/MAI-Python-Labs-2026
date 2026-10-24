
"""Relier l'exécuteur concurrent aux tâches et rapports SQLite (Lab 3)."""

from __future__ import annotations

import argparse
import sqlite3
from concurrent.futures import Future
from contextlib import closing
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable
from threading import Lock

from .state_integrity import SQLiteStateInspector
from .executor import BoundedJobExecutor
from .jobs import AnalysisJob, JobStatus
from .sqlite_jobs import SQLiteJobRepository
from .sqlite_reports import SQLiteReportRepository
from .idempotency import (
    RegistrationResult,
    SQLiteIdempotencyRegistry,
)

class PersistentAnalysisService:
    """Exécuter une analyse et conserver automatiquement son résultat."""

    def __init__(
        self,
        database_path: str | Path,
        concurrency_limit: int = 3,
        queue_limit: int = 10,
    ) -> None:
        self.path = Path(database_path)
        self.jobs = SQLiteJobRepository(self.path)
        self.reports = SQLiteReportRepository(self.path)
        self.idempotency = SQLiteIdempotencyRegistry(self.path)
        self.state_inspector = SQLiteStateInspector(self.path)
        self._idempotency_lock = Lock()
        self._idempotency_futures: dict[str, Future[dict]] = {}
        self.executor = BoundedJobExecutor(
            concurrency_limit,
            queue_limit,
        )

    def _schedule(
        self,
        job: AnalysisJob,
        analyzer: Callable[[], dict],
    ) -> Future[dict]:
        """Lancer une tâche déjà enregistrée dans SQLite."""

        def run() -> dict:
            try:
                self.jobs.update_status(job)

                result = analyzer()

                self.reports.complete_success(
                    job.job_id,
                    result,
                )

                return result

            except Exception as exc:
                failed = replace(
                    job,
                    status=JobStatus.FAILED,
                    finished_at=datetime.now(timezone.utc),
                    error=str(exc),
                )

                self.jobs.update_status(failed)
                raise

        return self.executor.submit(job, run)

    def submit(
        self,
        job: AnalysisJob,
        analyzer: Callable[[], dict],
    ) -> Future[dict]:
        """Soumettre une tâche sans clé d'idempotence."""

        if job.status is not JobStatus.QUEUED:
            raise ValueError(
                "La tâche doit être en attente (queued)"
            )

        self.jobs.add(job)

        try:
            return self._schedule(job, analyzer)

        except Exception:
            with closing(
                sqlite3.connect(self.path)
            ) as connection:
                with connection:
                    connection.execute("""
                        DELETE FROM jobs
                        WHERE job_id = ?
                          AND status = 'queued'
                    """, (job.job_id,))

            raise

    def submit_idempotent(
        self,
        idempotency_key: str,
        job: AnalysisJob,
        analyzer: Callable[[], dict],
    ) -> tuple[RegistrationResult, Future[dict] | None]:
        """Exécuter une seule fois une demande identifiée."""

        with self._idempotency_lock:
            registration = self.idempotency.register(
                idempotency_key,
                job,
            )

            if not registration.created:
                existing_future = (
                    self._idempotency_futures.get(
                        registration.job_id
                    )
                )

                return registration, existing_future

            try:
                future = self._schedule(
                    job,
                    analyzer,
                )

            except Exception:
                self.idempotency.discard_unstarted(
                    idempotency_key,
                    registration.job_id,
                )
                raise

            self._idempotency_futures[
                registration.job_id
            ] = future

            return registration, future



    def cancel(self, job_id: str) -> bool:
        """Annuler une tâche en attente et enregistrer son état."""

        cancelled = self.executor.cancel(job_id)

        if not cancelled:
            return False

        # La tâche a été annulée avant son exécution.
        # Retrouver son état enregistré dans SQLite.
        saved = self.jobs.get(job_id)

        if saved is None:
            raise RuntimeError(
                f"Tâche annulée mais absente de SQLite : {job_id}"
            )

        saved.transition(JobStatus.CANCELLED)
        self.jobs.update_status(saved)

        return True


    def shutdown(self) -> None:
        self.executor.shutdown(wait=True)

    def __enter__(self) -> PersistentAnalysisService:
        return self

    def __exit__(
        self,
        exc_type,
        exc_value,
        traceback,
    ) -> None:
        self.shutdown()


def main() -> None:
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--db",
        type=Path,
        default=Path("data/lab3/jobs.sqlite3"),
    )

    args = parser.parse_args()

    with PersistentAnalysisService(args.db) as service:
        job_id = "persistent-demo-001"
        previous = service.jobs.get(job_id)

        if previous is None:
            job = AnalysisJob(
                job_id=job_id,
                submission_id="demo-submission-001",
                submission_hash="demo-hash-001",
                analyzer_id="demo-analyzer",
                config_hash="config-v1",
            )

            future = service.submit(
                job,
                lambda: {
                    "score": 0.75,
                    "review_required": True,
                },
            )

            future.result(timeout=10)
            print("Analyse exécutée et sauvegardée")

        else:
            print("Analyse retrouvée après redémarrage")

        saved = service.jobs.get(job_id)
        report = service.reports.get(job_id)

        print(
            "Statut enregistré :",
            saved.status.value,
        )
        print(
            "Rapport enregistré :",
            report["result"] if report else None,
        )
        print("Base SQLite :", args.db)


if __name__ == "__main__":
    main()
