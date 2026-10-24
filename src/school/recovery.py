
"""Récupérer les tâches interrompues après un redémarrage."""

from __future__ import annotations

import argparse
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from .jobs import AnalysisJob, JobStatus
from .sqlite_jobs import SQLiteJobRepository


INTERRUPTED_RUNNING = (
    "Interruption du processus : résultat inconnu ; "
    "nouvelle tentative avec un nouvel identifiant nécessaire"
)

INTERRUPTED_QUEUED = (
    "Interruption du processus : tâche jamais exécutée ; "
    "nouvelle soumission nécessaire"
)


def recover_interrupted_jobs(
    database_path: str | Path,
) -> dict[str, int]:
    """Clore les tâches inachevées, sans worker actif."""

    path = Path(database_path)

    # Assurer la présence de la table jobs.
    SQLiteJobRepository(path)

    now = datetime.now(timezone.utc).isoformat()

    with closing(
        sqlite3.connect(path, timeout=5)
    ) as connection:

        connection.execute("PRAGMA foreign_keys = ON")

        with connection:
            connection.execute("BEGIN IMMEDIATE")

            # Vérifier qu'aucune tâche inachevée
            # ne possède déjà un rapport enregistré.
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
                        "Rapport présent pour une tâche "
                        "non terminée : "
                        f"{inconsistent[0]}"
                    )

            # Clore les tâches interrompues en cours.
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

            # Clore les tâches abandonnées en attente.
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
        description="Récupération après interruption."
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
        help="Créer des tâches fictives pour la démo.",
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
        "ATTENTION : exécuter uniquement "
        "si aucun worker n'utilise cette base."
    )

    result = recover_interrupted_jobs(args.db)

    print(
        "RUNNING récupérées :",
        result["running_recovered"],
    )

    print(
        "QUEUED récupérées :",
        result["queued_recovered"],
    )

    print("Base :", args.db)


if __name__ == "__main__":
    main()
