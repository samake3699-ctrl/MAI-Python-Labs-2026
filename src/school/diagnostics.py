
"""Journaux structurés et diagnostic du Lab 4."""

from __future__ import annotations

import json
import sqlite3

from collections import Counter
from contextlib import closing
from pathlib import Path

from .failures import AnalysisFailure


JOB_STATUSES = (
    "queued",
    "running",
    "succeeded",
    "failed",
    "cancelled",
    "timed_out",
)


def safe_error_code(value: str | None) -> str | None:
    """Éviter de publier des messages ou secrets dans les logs."""

    if value is None:
        return None

    # N'autoriser que des codes symboliques connus, jamais du texte libre.
    # Une expression reguliere seule pourrait laisser passer un token secret.
    allowed = {
        "DB_BUSY", "SQLITE_BUSY", "DATABASE_UNAVAILABLE",
        "INVALID_SCHEMA", "PLUGIN_INVALID_DATA",
        "PROCESS_INTERRUPTED", "TIMEOUT",
    }
    if value in allowed:
        return value

    return "REDACTED_ERROR_CODE"



def safe_job_error(error: BaseException) -> str:
    """Code stable sans texte libre d'exception ni secret utilisateur.

    La cause originale reste disponible dans l'exception transmise au
    programme appelant; elle n'est pas persistee dans jobs.error.
    """
    if isinstance(error, AnalysisFailure):
        return safe_error_code(error.error_code) or "ANALYSIS_FAILED"
    if isinstance(error, TimeoutError):
        return "TIMEOUT"
    if isinstance(error, sqlite3.Error):
        return "DATABASE_UNAVAILABLE"
    if isinstance(error, (ValueError, TypeError)):
        return "ANALYSIS_INPUT_ERROR"
    return "ANALYSIS_FAILED"


def collect_diagnostics(
    database_path: str | Path,
) -> dict:
    """Lire les états et tentatives enregistrés dans SQLite."""

    path = Path(database_path)

    if not path.is_file():
        raise FileNotFoundError(
            f"Base SQLite introuvable : {path}"
        )

    with closing(sqlite3.connect(path)) as connection:
        connection.row_factory = sqlite3.Row

        status_rows = connection.execute("""
            SELECT status, COUNT(*) AS total
            FROM jobs
            GROUP BY status
        """).fetchall()

        attempt_rows = connection.execute("""
            SELECT
                correlation_id,
                job_id,
                attempt_no,
                status,
                duration_ms,
                error_code,
                analyzer_version,
                started_at,
                finished_at
            FROM job_attempts
            ORDER BY job_id, attempt_no
        """).fetchall()

    counts = {
        status: 0
        for status in JOB_STATUSES
    }

    for row in status_rows:
        counts[row["status"]] = row["total"]

    events = []

    for row in attempt_rows:
        events.append({
            "correlation_id": row["correlation_id"],
            "job_id": row["job_id"],
            "attempt_no": row["attempt_no"],
            "status": row["status"],
            "duration_ms": row["duration_ms"],
            "error_code": safe_error_code(
                row["error_code"]
            ),
            "analyzer_version": row["analyzer_version"],
            "started_at": row["started_at"],
            "finished_at": row["finished_at"],
        })

    attempts_per_job = Counter(
        event["job_id"]
        for event in events
    )

    retries = sum(
        max(0, count - 1)
        for count in attempts_per_job.values()
    )

    durations = [
        event["duration_ms"]
        for event in events
        if event["duration_ms"] is not None
    ]

    total_duration = sum(durations)

    average_duration = (
        total_duration / len(durations)
        if durations else 0.0
    )

    summary = {
        "total_jobs": sum(counts.values()),
        "jobs_by_status": counts,
        "total_attempts": len(events),
        "retry_count": retries,
        "total_attempt_duration_ms": round(
            total_duration, 3
        ),
        "average_attempt_duration_ms": round(
            average_duration, 3
        ),
    }

    return {
        "summary": summary,
        "events": events,
    }


def export_diagnostics(
    database_path: str | Path,
    output_directory: str | Path,
) -> dict:
    """Exporter le résumé JSON et le journal JSONL."""

    report = collect_diagnostics(database_path)

    output = Path(output_directory)
    output.mkdir(parents=True, exist_ok=True)

    summary_path = output / "diagnostic_summary.json"
    logs_path = output / "diagnostic_logs.jsonl"

    summary_path.write_text(
        json.dumps(
            report["summary"],
            ensure_ascii=False,
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )

    with logs_path.open(
        "w",
        encoding="utf-8",
    ) as file:
        for event in report["events"]:
            file.write(
                json.dumps(
                    event,
                    ensure_ascii=False,
                ) + "\n"
            )

    return report
