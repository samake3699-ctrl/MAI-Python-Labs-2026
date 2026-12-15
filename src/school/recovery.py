
"""Восстановление состояния после прерывания."""

from __future__ import annotations

import argparse
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from .jobs import AnalysisJob, JobStatus
from .sqlite_jobs import SQLiteJobRepository


INTERRUPTED_RUNNING = (
    "Прерывание процесса: результат неизвестен; "
    "требуется новая попытка с новым идентификатором"
)

INTERRUPTED_QUEUED = (
    "Прерывание процесса: задание не выполнялось; "
    "необходима повторная отправка"
)


def recover_interrupted_jobs(
    database_path: str | Path,
) -> dict[str, int]:
    """Управление заданиями и ограничением конкурентного выполнения."""

    path = Path(database_path)

    # Управление заданиями и ограничением конкурентного выполнения.
    SQLiteJobRepository(path)

    now = datetime.now(timezone.utc).isoformat()

    with closing(
        sqlite3.connect(path, timeout=5)
    ) as connection:

        connection.execute("PRAGMA foreign_keys = ON")

        with connection:
            connection.execute("BEGIN IMMEDIATE")

            # Проверка корректности и ожидаемого поведения.
            # Формирование и сохранение результатов анализа.
            table_exists = connection.execute(
                "SELECT 1 FROM sqlite_master "
                "WHERE type='table' "
                "AND name='analysis_reports'"
            ).fetchone()

            if table_exists:
                inconsistent = connection.execute("""
                    SELECT jobs.job_id
                    FROM jobs
                    JOIN analysis_reports AS reports
                      ON reports.job_id = jobs.job_id
                    WHERE jobs.status IN ('queued', 'running')
                    LIMIT 1
                """).fetchone()

                if inconsistent:
                    raise RuntimeError(
                        "Отчёт уже существует для задания "
                        "с незавершённым статусом: "
                        f"{inconsistent[0]}"
                    )

            # Восстановление состояния после прерывания.
            running = connection.execute("""
                UPDATE jobs
                   SET status = 'failed',
                       finished_at = ?,
                       error = ?
                 WHERE status = 'running'
            """, (
                now,
                INTERRUPTED_RUNNING,
            )).rowcount

            # Управление временем выполнения и остановкой операций.
            queued = connection.execute("""
                UPDATE jobs
                   SET status = 'failed',
                       finished_at = ?,
                       error = ?
                 WHERE status = 'queued'
            """, (
                now,
                INTERRUPTED_QUEUED,
            )).rowcount

    return {
        "running_recovered": running,
        "queued_recovered": queued,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Восстановление после прерывания."
    )

    parser.add_argument(
        "--db",
        type=Path,
        default=Path(
            "data/lab3/recovery_demo.sqlite3"
        ),
    )

    parser.add_argument(
        "--demo",
        action="store_true",
        help="Создать демонстрационные задания.",
    )

    args = parser.parse_args()

    if args.demo:
        repository = SQLiteJobRepository(args.db)

        if repository.get(
            "recovery-demo-running"
        ) is None:

            running = AnalysisJob(
                job_id="recovery-demo-running",
                submission_id="demo-sub-running",
                submission_hash="demo-hash-1",
                analyzer_id="demo-analyzer",
                config_hash="demo-config",
            )

            repository.add(running)
            running.transition(JobStatus.RUNNING)
            repository.update_status(running)

        if repository.get(
            "recovery-demo-queued"
        ) is None:

            repository.add(
                AnalysisJob(
                    job_id="recovery-demo-queued",
                    submission_id="demo-sub-queued",
                    submission_hash="demo-hash-2",
                    analyzer_id="demo-analyzer",
                    config_hash="demo-config",
                )
            )

    print(
        "ВНИМАНИЕ: выполнять только "
        "если ни один worker не использует эту базу."
    )

    result = recover_interrupted_jobs(args.db)

    print(
        "Восстановлено заданий RUNNING:",
        result["running_recovered"],
    )

    print(
        "Восстановлено заданий QUEUED:",
        result["queued_recovered"],
    )

    print("Base :", args.db)


if __name__ == "__main__":
    main()
