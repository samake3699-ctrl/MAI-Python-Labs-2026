
"""Работа с постоянным хранилищем SQLite и согласованностью данных."""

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
    """Работа с постоянным хранилищем SQLite и согласованностью данных."""

    def __init__(
        self,
        database_path: str | Path,
        concurrency_limit: int = 3,
        queue_limit: int = 10,
        retry_policy: RetryPolicy | None = None,
    ) -> None:

        self.path = Path(database_path)

        # Работа с постоянным хранилищем SQLite и согласованностью данных.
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

        # Пояснение к реализации компонента.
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
        """Управление заданиями и ограничением конкурентного выполнения."""

        def run() -> dict:

            try:
                # Управление заданиями и ограничением конкурентного выполнения.
                self.jobs.update_status(job)

                attempt_count = 0

                def tracked_analyzer() -> dict:
                    nonlocal attempt_count

                    attempt_count += 1
                    attempt_no = attempt_count

                    # Пояснение к реализации компонента.
                    # Управление заданиями и ограничением конкурентного выполнения.
                    correlation_id = job.job_id

                    # Пояснение к реализации компонента.
                    # Обработка и анализ учебных работ.
                    actual_version = getattr(analyzer, "analyzer_version", None)
                    analyzer_version = (
                        actual_version
                        if isinstance(actual_version, str) and actual_version.strip()
                        else "unknown"
                    )

                    # Пояснение к реализации компонента.
                    self.attempts.start(
                        job_id=job.job_id,
                        attempt_no=attempt_no,
                        correlation_id=correlation_id,
                        analyzer_version=analyzer_version,
                    )

                    start_time = time.perf_counter()

                    try:
                        # Обработка и анализ учебных работ.
                        result = analyzer()

                    except Exception as exc:
                        duration_ms = (
                            time.perf_counter() - start_time
                        ) * 1000

                        if isinstance(exc, AnalysisFailure):
                            error_code = safe_error_code(exc.error_code)
                        else:
                            error_code = type(exc).__name__

                        # Пояснение к реализации компонента.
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

                        # Пояснение к реализации компонента.
                        self.attempts.finish(
                            job_id=job.job_id,
                            attempt_no=attempt_no,
                            status="succeeded",
                            duration_ms=duration_ms,
                        )

                        return result

                # Обработка и анализ учебных работ.
                # Пояснение к реализации компонента.
                result = execute_with_retry(
                    operation=tracked_analyzer,
                    policy=self.retry_policy,
                )

                # Формирование и сохранение результатов анализа.
                # Пояснение к реализации компонента.
                # Пояснение к реализации компонента.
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
        """Управление заданиями и ограничением конкурентного выполнения."""

        if job.status is not JobStatus.QUEUED:
            raise ValueError(
                "Задание должно находиться в статусе queued"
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
        """Пояснение к реализации компонента."""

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
        """Управление временем выполнения и остановкой операций."""

        cancelled = self.executor.cancel(job_id)

        if not cancelled:
            return False

        saved = self.jobs.get(job_id)

        if saved is None:
            raise RuntimeError(
                f"Задание отменено, но отсутствует в SQLite: {job_id}"
            )

        saved.transition(JobStatus.CANCELLED)

        self.jobs.update_status(saved)

        return True

    def shutdown(self) -> None:
        """Управление временем выполнения и остановкой операций."""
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
    """Работа с постоянным хранилищем SQLite и согласованностью данных."""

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

            print("Анализ выполнен и сохранён")

        else:
            print("Анализ найден после перезапуска")

        saved = service.jobs.get(job_id)
        report = service.reports.get(job_id)

        print(
            "Статус сохранён:",
            saved.status.value,
        )

        print(
            "Отчёт сохранён:",
            report["result"] if report else None,
        )

        print("Base SQLite :", args.db)


if __name__ == "__main__":
    main()
