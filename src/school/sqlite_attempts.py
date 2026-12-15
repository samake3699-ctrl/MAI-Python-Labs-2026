
"""Обработка и анализ учебных работ."""

from __future__ import annotations

import sqlite3

from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path


class SQLiteAttemptRepository:
    """Работа с постоянным хранилищем SQLite и согласованностью данных."""

    def __init__(self, database_path: str | Path):
        self.path = Path(database_path)

        if str(self.path) == ":memory:":
            raise ValueError(
                "Используйте постоянный файл SQLite"
            )

        self.path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        with closing(self._connect()) as connection:
            with connection:
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS job_attempts (
                        job_id TEXT NOT NULL,
                        attempt_no INTEGER NOT NULL
                            CHECK (attempt_no >= 1),

                        correlation_id TEXT NOT NULL,
                        analyzer_version TEXT NOT NULL,

                        status TEXT NOT NULL
                            CHECK (
                                status IN (
                                    'running',
                                    'succeeded',
                                    'failed',
                                    'interrupted'
                                )
                            ),

                        started_at TEXT NOT NULL,
                        finished_at TEXT,
                        duration_ms REAL
                            CHECK (
                                duration_ms IS NULL
                                OR duration_ms >= 0
                            ),
                        error_code TEXT,

                        PRIMARY KEY (job_id, attempt_no),

                        FOREIGN KEY (job_id)
                            REFERENCES jobs(job_id)
                    )
                """)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.path,
            timeout=5,
        )

        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")

        return connection

    def start(
        self,
        job_id: str,
        attempt_no: int,
        correlation_id: str,
        analyzer_version: str,
    ) -> None:
        """Пояснение к реализации компонента."""

        if attempt_no < 1:
            raise ValueError(
                "attempt_no должен быть >= 1"
            )

        if not job_id or not correlation_id or not analyzer_version:
            raise ValueError(
                "идентификаторы et version obligatoires"
            )

        now = datetime.now(
            timezone.utc
        ).isoformat()

        with closing(self._connect()) as connection:
            with connection:
                connection.execute("""
                    INSERT INTO job_attempts (
                        job_id,
                        attempt_no,
                        correlation_id,
                        analyzer_version,
                        status,
                        started_at
                    )
                    VALUES (?, ?, ?, ?, 'running', ?)
                """, (
                    job_id,
                    attempt_no,
                    correlation_id,
                    analyzer_version,
                    now,
                ))

    def finish(
        self,
        job_id: str,
        attempt_no: int,
        status: str,
        duration_ms: float,
        error_code: str | None = None,
    ) -> None:
        """Пояснение к реализации компонента."""

        allowed = {
            "succeeded",
            "failed",
            "interrupted",
        }

        if status not in allowed:
            raise ValueError(
                f"Некорректный итоговый статус: {status}"
            )

        if duration_ms < 0:
            raise ValueError(
                "duration_ms должен быть неотрицательным"
            )

        if status == "succeeded" and error_code is not None:
            raise ValueError(
                "Успешная попытка не должна содержать ошибку"
            )

        now = datetime.now(
            timezone.utc
        ).isoformat()

        with closing(self._connect()) as connection:
            with connection:
                cursor = connection.execute("""
                    UPDATE job_attempts
                    SET status = ?,
                        finished_at = ?,
                        duration_ms = ?,
                        error_code = ?
                    WHERE job_id = ?
                      AND attempt_no = ?
                      AND status = 'running'
                """, (
                    status,
                    now,
                    duration_ms,
                    error_code,
                    job_id,
                    attempt_no,
                ))

                if cursor.rowcount != 1:
                    raise ValueError(
                        "Попытка не найдена или уже завершена"
                    )

    def list_for_job(self, job_id: str) -> list[dict]:
        """Управление заданиями и ограничением конкурентного выполнения."""

        with closing(self._connect()) as connection:
            rows = connection.execute("""
                SELECT *
                FROM job_attempts
                WHERE job_id = ?
                ORDER BY attempt_no
            """, (job_id,)).fetchall()

        return [
            dict(row)
            for row in rows
        ]

    def count_for_job(self, job_id: str) -> int:
        """Управление заданиями и ограничением конкурентного выполнения."""

        with closing(self._connect()) as connection:
            return connection.execute("""
                SELECT COUNT(*)
                FROM job_attempts
                WHERE job_id = ?
            """, (job_id,)).fetchone()[0]
