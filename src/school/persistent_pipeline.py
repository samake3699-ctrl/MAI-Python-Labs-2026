
"""Exécution concurrente, persistance SQLite et retries (Labs 3 et 4)."""

from __future__ import annotations

import argparse
import sqlite3
import time

from concurrent.futures import Future
from contextlib import closing
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Callable

from .state_integrity import SQLiteStateInspector
from .executor import BoundedJobExecutor
from .jobs import AnalysisJob, JobStatus
from .sqlite_jobs import SQLiteJobRepository
from .sqlite_reports import SQLiteReportRepository
from .idempotency import (
    RegistrationResult,
    SQLiteIdempotencyRegistry,
)

# Lab 4
from .failures import AnalysisFailure
from .retry_policy import RetryPolicy
from .retry_runner import execute_with_retry
from .sqlite_attempts import SQLiteAttemptRepository
from .diagnostics import safe_error_code, safe_job_error


class PersistentAnalysisService:
    """Exécuter les analyses avec stockage SQLite."""

    def __init__(
        self,
        database_path: str | Path,
        concurrency_limit: int = 3,
        queue_limit: int = 10,
        retry_policy: RetryPolicy | None = None,
    ) -> None:

        self.path = Path(database_path)

        # Dépôts SQLite
        self.jobs = SQLiteJobRepository(self.path)
        self.reports = SQLiteReportRepository(self.path)
        self.attempts = SQLiteAttemptRepository(self.path)

        self.idempotency = SQLiteIdempotencyRegistry(
            self.path
        )

        self.state_inspector = SQLiteStateInspector(
            self.path
        )

        self._idempotency_lock = Lock()
        self._idempotency_futures: dict[
            str, Future[dict]
        ] = {}

        # Politique des nouvelles tentatives
        self.retry_policy = (
            retry_policy
            if retry_policy is not None
            else RetryPolicy()
        )

        self.executor = BoundedJobExecutor(
            concurrency_limit,
            queue_limit,
        )

    def _schedule(
        self,
        job: AnalysisJob,
        analyzer: Callable[[], dict],
    ) -> Future[dict]:
        """Exécuter une tâche et enregistrer ses tentatives."""

        def run() -> dict:

            try:
                # Démarrage de la tâche principale
                self.jobs.update_status(job)

                attempt_count = 0

                def tracked_analyzer() -> dict:
                    nonlocal attempt_count

                    attempt_count += 1
                    attempt_no = attempt_count

                    # Identifiant de corrélation simple :
                    # toutes les tentatives partagent le job_id.
                    correlation_id = job.job_id

                    # La version réelle sera fournie
                    # par la configuration des analyseurs.
                    actual_version = getattr(analyzer, "analyzer_version", None)
                    analyzer_version = (
                        actual_version
                        if isinstance(actual_version, str) and actual_version.strip()
                        else "unknown"
                    )

                    # Enregistrer le début de la tentative.
                    self.attempts.start(
                        job_id=job.job_id,
                        attempt_no=attempt_no,
                        correlation_id=correlation_id,
                        analyzer_version=analyzer_version,
                    )

                    start_time = time.perf_counter()

                    try:
                        # Exécution réelle de l'analyseur
                        result = analyzer()

                    except Exception as exc:
                        duration_ms = (
                            time.perf_counter() - start_time
                        ) * 1000

                        if isinstance(exc, AnalysisFailure):
                            error_code = safe_error_code(exc.error_code)
                        else:
                            error_code = type(exc).__name__

                        # Conserver la tentative échouée.
                        self.attempts.finish(
                            job_id=job.job_id,
                            attempt_no=attempt_no,
                            status="failed",
                            duration_ms=duration_ms,
                            error_code=error_code,
                        )

                        raise

                    else:
                        duration_ms = (
                            time.perf_counter() - start_time
                        ) * 1000

                        # Conserver la tentative réussie.
                        self.attempts.finish(
                            job_id=job.job_id,
                            attempt_no=attempt_no,
                            status="succeeded",
                            duration_ms=duration_ms,
                        )

                        return result

                # Le retry_runner appelle tracked_analyzer.
                # Chaque tentative est enregistrée séparément.
                result = execute_with_retry(
                    operation=tracked_analyzer,
                    policy=self.retry_policy,
                )

                # Enregistrer le rapport final.
                # Cette opération ne fait pas partie
                # des retries de calcul.
                self.reports.complete_success(
                    job.job_id,
                    result,
                )

                return result

            except Exception as exc:

                failed = replace(
                    job,
                    status=JobStatus.FAILED,
                    finished_at=datetime.now(
                        timezone.utc
                    ),
                    error=safe_job_error(exc),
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
            return self._schedule(
                job,
                analyzer,
            )

        except Exception:

            with closing(
                sqlite3.connect(self.path)
            ) as connection:

                with connection:
                    connection.execute(
                        """
                        DELETE FROM jobs
                        WHERE job_id = ?
                          AND status = 'queued'
                        """,
                        (job.job_id,),
                    )

            raise

    def submit_idempotent(
        self,
        idempotency_key: str,
        job: AnalysisJob,
        analyzer: Callable[[], dict],
    ) -> tuple[
        RegistrationResult,
        Future[dict] | None,
    ]:
        """Empêcher la création de demandes identiques."""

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
        """Annuler une tâche en attente."""

        cancelled = self.executor.cancel(job_id)

        if not cancelled:
            return False

        saved = self.jobs.get(job_id)

        if saved is None:
            raise RuntimeError(
                f"Tâche annulée mais absente de SQLite : {job_id}"
            )

        saved.transition(JobStatus.CANCELLED)

        self.jobs.update_status(saved)

        return True

    def shutdown(self) -> None:
        """Arrêter proprement les workers."""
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
    """Démonstration du pipeline SQLite."""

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
