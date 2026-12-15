
"""Работа с постоянным хранилищем SQLite и согласованностью данных."""

from __future__ import annotations

import argparse
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from .jobs import AnalysisJob, JobStatus


class SQLiteJobRepository:
    """Восстановление состояния после прерывания."""

    def __init__(self, database_path: str | Path):
        self.path = Path(database_path)

        if str(self.path) == ":memory:":
            raise ValueError(
                "На этом этапе нужен файл SQLite"
            )

        self.path.parent.mkdir(
            parents=True, exist_ok=True
        )

        with closing(self._connect()) as connection:
            with connection:
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS jobs (
                        job_id TEXT PRIMARY KEY,
                        submission_id TEXT NOT NULL,
                        submission_hash TEXT NOT NULL,
                        analyzer_id TEXT NOT NULL,
                        config_hash TEXT NOT NULL,
                        attempt_no INTEGER NOT NULL
                            CHECK (attempt_no >= 1),
                        status TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        started_at TEXT,
                        finished_at TEXT,
                        error TEXT
                    )
                """)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.path,
            timeout=5,
        )
        connection.row_factory = sqlite3.Row
        return connection

    def add(self, job: AnalysisJob) -> None:
        """Управление заданиями и ограничением конкурентного выполнения."""

        with closing(self._connect()) as connection:
            with connection:
                connection.execute("""
                    INSERT INTO jobs (
                        job_id,
                        submission_id,
                        submission_hash,
                        analyzer_id,
                        config_hash,
                        attempt_no,
                        status,
                        created_at,
                        started_at,
                        finished_at,
                        error
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    job.job_id,
                    job.submission_id,
                    job.submission_hash,
                    job.analyzer_id,
                    job.config_hash,
                    job.attempt_no,
                    job.status.value,
                    job.created_at.isoformat(),
                    (
                        job.started_at.isoformat()
                        if job.started_at else None
                    ),
                    (
                        job.finished_at.isoformat()
                        if job.finished_at else None
                    ),
                    job.error,
                ))

    def update_status(self, job: AnalysisJob) -> None:
        """Управление заданиями и ограничением конкурентного выполнения."""

        with closing(self._connect()) as connection:
            with connection:
                cursor = connection.execute("""
                    UPDATE jobs
                    SET status = ?,
                        started_at = ?,
                        finished_at = ?,
                        error = ?
                    WHERE job_id = ?
                """, (
                    job.status.value,
                    (
                        job.started_at.isoformat()
                        if job.started_at else None
                    ),
                    (
                        job.finished_at.isoformat()
                        if job.finished_at else None
                    ),
                    job.error,
                    job.job_id,
                ))

                if cursor.rowcount != 1:
                    raise KeyError(
                        f"Неизвестное задание: {job.job_id}"
                    )

    def get(self, job_id: str) -> AnalysisJob | None:
        """Работа с постоянным хранилищем SQLite и согласованностью данных."""

        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM jobs WHERE job_id = ?",
                (job_id,),
            ).fetchone()

        if row is None:
            return None

        return AnalysisJob(
            job_id=row["job_id"],
            submission_id=row["submission_id"],
            submission_hash=row["submission_hash"],
            analyzer_id=row["analyzer_id"],
            config_hash=row["config_hash"],
            attempt_no=row["attempt_no"],
            status=JobStatus(row["status"]),
            created_at=datetime.fromisoformat(
                row["created_at"]
            ),
            started_at=(
                datetime.fromisoformat(row["started_at"])
                if row["started_at"] else None
            ),
            finished_at=(
                datetime.fromisoformat(row["finished_at"])
                if row["finished_at"] else None
            ),
            error=row["error"],
        )

    def count(self) -> int:
        """Управление заданиями и ограничением конкурентного выполнения."""

        with closing(self._connect()) as connection:
            return connection.execute(
                "SELECT COUNT(*) FROM jobs"
            ).fetchone()[0]


def main() -> None:
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--db",
        type=Path,
        default=Path("data/lab3/jobs.sqlite3"),
    )

    args = parser.parse_args()
    repo = SQLiteJobRepository(args.db)

    job = repo.get("demo-job-001")

    if job is None:
        repo.add(
            AnalysisJob(
                job_id="demo-job-001",
                submission_id="demo-sub-001",
                submission_hash="demo-hash",
                analyzer_id="length",
                config_hash="config-v1",
            )
        )
        print("Новое задание сохранено")
    else:
        print("Задание найдено в SQLite")

    saved = repo.get("demo-job-001")

    print(
        f"ID : {saved.job_id} | "
        f"состояние: {saved.status.value}"
    )

    print(
        f"Сохранено заданий: {repo.count()}"
    )

    print(f"Base SQLite : {args.db}")


if __name__ == "__main__":
    main()
