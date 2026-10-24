
"""Rapports SQLite : sauvegarde atomique du résultat et du statut."""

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
    """Stocker les rapports des tâches dans SQLite."""

    def __init__(self, database_path: str | Path):
        self.path = Path(database_path)

        if str(self.path) == ":memory:":
            raise ValueError("Utiliser un fichier SQLite")

        self.path.parent.mkdir(parents=True, exist_ok=True)

        # S'assurer que la table jobs existe.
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

                # Interdire de passer à succeeded
                # sans avoir enregistré un rapport.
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
        """Enregistrer rapport et réussite dans une transaction."""

        if not isinstance(result, dict) or not result:
            raise ValueError(
                "Le rapport doit être un dictionnaire non vide"
            )

        if not all(
            isinstance(key, str)
            for key in result
        ):
            raise ValueError(
                "Les clés du rapport doivent être des chaînes"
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
                # Protéger l'opération contre les
                # modifications concurrentes.
                connection.execute("BEGIN IMMEDIATE")

                job = connection.execute(
                    "SELECT * FROM jobs WHERE job_id = ?",
                    (job_id,),
                ).fetchone()

                if job is None:
                    raise KeyError(
                        f"Tâche inconnue : {job_id}"
                    )

                if job["status"] != JobStatus.RUNNING.value:
                    raise ValueError(
                        "Le rapport exige une tâche en cours (running)"
                    )

                # Première opération : sauvegarder le rapport.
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

                # Deuxième opération : enregistrer la réussite.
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
                        "État de tâche modifié simultanément"
                    )

                # Si aucune erreur ne survient,
                # la transaction est validée automatiquement.

    def get(self, job_id: str) -> dict | None:
        """Retrouver un rapport sauvegardé."""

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
        """Compter les rapports enregistrés."""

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

        print("Rapport et réussite enregistrés ensemble")
    else:
        print("Rapport retrouvé après une nouvelle exécution")

    print("Statut :", jobs.get(job_id).status.value)
    print("Rapport :", reports.get(job_id)["result"])
    print("Nombre de rapports :", reports.count())
    print("Base SQLite :", args.db)


if __name__ == "__main__":
    main()
