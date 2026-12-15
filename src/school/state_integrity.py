
"""Работа с постоянным хранилищем SQLite и согласованностью данных."""

from __future__ import annotations

import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

from .jobs import JobStatus
from .sqlite_reports import SQLiteReportRepository


class SQLiteStateInspector:
    """Пояснение к реализации компонента."""

    def __init__(self, database_path: str | Path):
        self.path = Path(database_path)

        SQLiteReportRepository(self.path)

        with closing(self._connect()) as connection:
            with connection:
                connection.execute("""
                    CREATE TRIGGER IF NOT EXISTS
                        jobs_valid_transition
                    BEFORE UPDATE OF status ON jobs
                    WHEN OLD.status != NEW.status
                      AND NOT (
                        (
                            OLD.status = 'queued'
                            AND NEW.status IN (
                                'running',
                                'cancelled',
                                'failed'
                            )
                        )
                        OR
                        (
                            OLD.status = 'running'
                            AND NEW.status IN (
                                'succeeded',
                                'failed',
                                'cancelled',
                                'timed_out'
                            )
                        )
                      )
                    BEGIN
                        SELECT RAISE(
                            ABORT,
                            'invalid job status transition'
                        );
                    END
                """)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.path,
            timeout=5,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def status(self, job_id: str) -> JobStatus | None:
        """Управление заданиями и ограничением конкурентного выполнения."""

        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT status FROM jobs WHERE job_id = ?",
                (job_id,),
            ).fetchone()

        if row is None:
            return None

        return JobStatus(row["status"])

    def audit(self) -> dict:
        """Работа с постоянным хранилищем SQLite и согласованностью данных."""

        with closing(self._connect()) as connection:
            rows = connection.execute("""
                SELECT
                    j.job_id,
                    j.status,
                    j.started_at,
                    j.finished_at,
                    CASE
                        WHEN r.job_id IS NULL THEN 0
                        ELSE 1
                    END AS has_report
                FROM jobs AS j
                LEFT JOIN analysis_reports AS r
                    ON r.job_id = j.job_id
                ORDER BY j.job_id
            """).fetchall()

        counts = Counter(
            row["status"] for row in rows
        )

        errors = []

        terminal = {
            "succeeded",
            "failed",
            "cancelled",
            "timed_out",
        }

        valid_statuses = {
            item.value for item in JobStatus
        }

        for row in rows:
            job_id = row["job_id"]
            status = row["status"]

            has_report = bool(row["has_report"])
            started = row["started_at"] is not None
            finished = row["finished_at"] is not None

            if status == "queued" and (
                started or finished
            ):
                errors.append(
                    f"{job_id}: QUEUED с временными метками выполнения"
                )

            if status == "running" and (
                not started or finished
            ):
                errors.append(
                    f"{job_id}: RUNNING с несогласованными временными метками"
                )

            if status in terminal and not finished:
                errors.append(
                    f"{job_id}: терминальный статус без finished_at"
                )

            if status == "succeeded" and not has_report:
                errors.append(
                    f"{job_id}: SUCCEEDED без отчёта"
                )

            if status != "succeeded" and has_report:
                errors.append(
                    f"{job_id}: отчёт со статусом {status}"
                )

            if status not in valid_statuses:
                errors.append(
                    f"{job_id}: неизвестный статус {status}"
                )

        return {
            "jobs": len(rows),
            "reports": sum(
                bool(row["has_report"]) for row in rows
            ),
            "statuses": {
                status.value: counts[status.value]
                for status in JobStatus
            },
            "consistent": not errors,
            "problems": errors,
        }
