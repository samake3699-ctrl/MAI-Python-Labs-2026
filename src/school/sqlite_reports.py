
"""Работа с постоянным хранилищем SQLite и согласованностью данных."""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from .jobs import AnalysisJob, JobStatus
from .sqlite_jobs import SQLiteJobRepository


class SQLiteReportRepository:
    """Работа с постоянным хранилищем SQLite и согласованностью данных."""

    def __init__(self, database_path: str | Path):
        self.path = Path(database_path)

        if str(self.path) == ":memory:":
            raise ValueError("Укажите файл SQLite")

        self.path.parent.mkdir(parents=True, exist_ok=True)

        # Управление заданиями и ограничением конкурентного выполнения.
        SQLiteJobRepository(self.path)

        with closing(self._connect()) as connection:
            with connection:
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS analysis_reports (
                        job_id TEXT PRIMARY KEY
                            REFERENCES jobs(job_id),
                        submission_id TEXT NOT NULL,
                        submission_hash TEXT NOT NULL,
                        analyzer_id TEXT NOT NULL,
                        config_hash TEXT NOT NULL,
                        attempt_no INTEGER NOT NULL,
                        result_json TEXT NOT NULL,
                        result_sha256 TEXT NOT NULL,
                        saved_at TEXT NOT NULL
                    )
                """)

                # Пояснение к реализации компонента.
                # Формирование и сохранение результатов анализа.
                connection.execute("""
                    CREATE TRIGGER IF NOT EXISTS
                        jobs_success_requires_report
                    BEFORE UPDATE OF status ON jobs
                    WHEN NEW.status = 'succeeded'
                      AND NOT EXISTS (
                        SELECT 1 FROM analysis_reports
                        WHERE job_id = NEW.job_id
                      )
                    BEGIN
                        SELECT RAISE(
                            ABORT,
                            'succeeded requires a saved report'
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

    def complete_success(
        self,
        job_id: str,
        result: dict,
    ) -> None:
        """Работа с постоянным хранилищем SQLite и согласованностью данных."""

        if not isinstance(result, dict) or not result:
            raise ValueError(
                "Отчёт должен быть непустым словарём"
            )

        if not all(
            isinstance(key, str)
            for key in result
        ):
            raise ValueError(
                "Ключи отчёта должны быть строками"
            )

        serialized = json.dumps(
            result,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )

        digest = hashlib.sha256(
            serialized.encode("utf-8")
        ).hexdigest()

        now = datetime.now(
            timezone.utc
        ).isoformat()

        with closing(self._connect()) as connection:
            with connection:
                # Пояснение к реализации компонента.
                # modifications concurrentes.
                connection.execute("BEGIN IMMEDIATE")

                job = connection.execute(
                    "SELECT * FROM jobs WHERE job_id = ?",
                    (job_id,),
                ).fetchone()

                if job is None:
                    raise KeyError(
                        f"Неизвестное задание: {job_id}"
                    )

                if job["status"] != JobStatus.RUNNING.value:
                    raise ValueError(
                        "Для отчёта необходимо выполняющееся задание (running)"
                    )

                # Формирование и сохранение результатов анализа.
                connection.execute("""
                    INSERT INTO analysis_reports (
                        job_id,
                        submission_id,
                        submission_hash,
                        analyzer_id,
                        config_hash,
                        attempt_no,
                        result_json,
                        result_sha256,
                        saved_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    job_id,
                    job["submission_id"],
                    job["submission_hash"],
                    job["analyzer_id"],
                    job["config_hash"],
                    job["attempt_no"],
                    serialized,
                    digest,
                    now,
                ))

                # Пояснение к реализации компонента.
                updated = connection.execute("""
                    UPDATE jobs
                    SET status = 'succeeded',
                        finished_at = ?,
                        error = NULL
                    WHERE job_id = ?
                      AND status = 'running'
                """, (now, job_id))

                if updated.rowcount != 1:
                    raise RuntimeError(
                        "Состояние задания было изменено параллельно"
                    )

                # Проверка ошибок и обработка исключений.
                # Работа с постоянным хранилищем SQLite и согласованностью данных.

    def get(self, job_id: str) -> dict | None:
        """Формирование и сохранение результатов анализа."""

        with closing(self._connect()) as connection:
            row = connection.execute(
                """
                SELECT *
                FROM analysis_reports
                WHERE job_id = ?
                """,
                (job_id,),
            ).fetchone()

        if row is None:
            return None

        return {
            "job_id": row["job_id"],
            "submission_id": row["submission_id"],
            "submission_hash": row["submission_hash"],
            "analyzer_id": row["analyzer_id"],
            "config_hash": row["config_hash"],
            "attempt_no": row["attempt_no"],
            "result": json.loads(row["result_json"]),
            "result_sha256": row["result_sha256"],
            "saved_at": row["saved_at"],
        }

    def count(self) -> int:
        """Формирование и сохранение результатов анализа."""

        with closing(self._connect()) as connection:
            return connection.execute(
                "SELECT COUNT(*) FROM analysis_reports"
            ).fetchone()[0]


def main() -> None:
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--db",
        type=Path,
        default=Path("data/lab3/jobs.sqlite3"),
    )

    args = parser.parse_args()

    jobs = SQLiteJobRepository(args.db)
    reports = SQLiteReportRepository(args.db)

    job_id = "demo-report-job-001"

    if jobs.get(job_id) is None:
        job = AnalysisJob(
            job_id=job_id,
            submission_id="demo-report-submission",
            submission_hash="demo-sha256",
            analyzer_id="stub",
            config_hash="demo-config-v1",
        )

        jobs.add(job)
        job.transition(JobStatus.RUNNING)
        jobs.update_status(job)

    if reports.get(job_id) is None:
        reports.complete_success(
            job_id,
            {
                "token_score": 0.75,
                "review_required": True,
            },
        )

        print("Отчёт и успешный статус сохранены атомарно")
    else:
        print("Отчёт найден после повторного запуска")

    print("Statut :", jobs.get(job_id).status.value)
    print("Отчёт:", reports.get(job_id)["result"])
    print("Количество отчётов:", reports.count())
    print("Base SQLite :", args.db)


if __name__ == "__main__":
    main()
