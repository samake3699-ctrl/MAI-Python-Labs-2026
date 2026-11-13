
"""Récupération atomique des tâches et tentatives du Lab 4."""

from __future__ import annotations

import sqlite3

from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from .sqlite_jobs import SQLiteJobRepository
from .sqlite_reports import SQLiteReportRepository
from .sqlite_attempts import SQLiteAttemptRepository
from .recovery import (
    INTERRUPTED_RUNNING,
    INTERRUPTED_QUEUED,
)


def recover_lab4_pipeline(
    database_path: str | Path,
) -> dict[str, int]:
    """
    Récupérer les tâches interrompues et leur historique.

    IMPORTANT :
    À appeler au démarrage uniquement lorsque
    aucun ancien worker n'utilise cette base.
    Les analyses ne sont pas relancées automatiquement.
    """

    path = Path(database_path)

    # Vérifier ou créer les tables nécessaires.
    SQLiteJobRepository(path)
    SQLiteReportRepository(path)
    SQLiteAttemptRepository(path)

    now = datetime.now(timezone.utc).isoformat()

    with closing(
        sqlite3.connect(path, timeout=5)
    ) as connection:

        connection.execute("PRAGMA foreign_keys = ON")

        # Une seule transaction pour toutes les corrections.
        with connection:
            connection.execute("BEGIN IMMEDIATE")

            # Détecter une incohérence éventuelle.
            inconsistent = connection.execute("""
                SELECT jobs.job_id
                FROM jobs
                JOIN analysis_reports AS reports
                    ON reports.job_id = jobs.job_id
                WHERE jobs.status IN ('queued', 'running')
                LIMIT 1
            """).fetchone()

            if inconsistent is not None:
                raise RuntimeError(
                    "Rapport présent pour une tâche "
                    f"inachevée : {inconsistent[0]}"
                )

            # Première opération :
            # marquer les tentatives restées en cours.
            interrupted_attempts = connection.execute("""
                UPDATE job_attempts
                SET status = 'interrupted',
                    finished_at = ?,
                    duration_ms = NULL,
                    error_code = 'PROCESS_INTERRUPTED'
                WHERE status = 'running'
                  AND job_id IN (
                      SELECT job_id
                      FROM jobs
                      WHERE status IN ('queued', 'running')
                  )
            """, (now,)).rowcount

            # Deuxième opération :
            # clôturer les tâches interrompues.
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

            # Troisième opération :
            # clôturer les tâches jamais démarrées.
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
        "attempts_interrupted": interrupted_attempts,
        "running_recovered": running,
        "queued_recovered": queued,
    }
