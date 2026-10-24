
"""Réservation atomique des demandes d'analyse avec SQLite."""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from .jobs import AnalysisJob, JobStatus
from .sqlite_jobs import SQLiteJobRepository


class IdempotencyConflictError(ValueError):
    """Même clé utilisée pour une demande différente."""


@dataclass(frozen=True)
class RegistrationResult:
    job_id: str
    created: bool


class SQLiteIdempotencyRegistry:
    """Associer une clé de requête à un seul job durable."""

    def __init__(self, database_path: str | Path):
        self.path = Path(database_path)

        SQLiteJobRepository(self.path)

        with closing(self._connect()) as connection:
            with connection:
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS idempotency_requests (
                        idempotency_key TEXT PRIMARY KEY,
                        request_sha256 TEXT NOT NULL,
                        job_id TEXT UNIQUE NOT NULL
                            REFERENCES jobs(job_id),
                        created_at TEXT NOT NULL
                            DEFAULT CURRENT_TIMESTAMP
                    )
                """)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.path,
            timeout=10,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    @staticmethod
    def _fingerprint(job: AnalysisJob) -> str:
        """Calculer l'empreinte des paramètres de la demande."""

        # job_id n'est pas inclus :
        # une demande répétée peut proposer un autre job_id.
        payload = {
            "submission_id": job.submission_id,
            "submission_hash": job.submission_hash,
            "analyzer_id": job.analyzer_id,
            "config_hash": job.config_hash,
            "attempt_no": job.attempt_no,
        }

        canonical = json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )

        return hashlib.sha256(
            canonical.encode("utf-8")
        ).hexdigest()

    def register(
        self,
        idempotency_key: str,
        job: AnalysisJob,
    ) -> RegistrationResult:
        """Enregistrer une demande et sa tâche atomiquement."""

        if (
            not isinstance(idempotency_key, str)
            or not 1 <= len(idempotency_key) <= 128
            or idempotency_key != idempotency_key.strip()
        ):
            raise ValueError(
                "Clé d'idempotence invalide "
                "(1 à 128 caractères)"
            )

        if (
            job.status is not JobStatus.QUEUED
            or job.started_at is not None
            or job.finished_at is not None
            or job.error is not None
        ):
            raise ValueError(
                "La nouvelle tâche doit être QUEUED "
                "et non démarrée"
            )

        fingerprint = self._fingerprint(job)

        with closing(self._connect()) as connection:
            with connection:
                connection.execute("BEGIN IMMEDIATE")

                existing = connection.execute(
                    """
                    SELECT job_id, request_sha256
                    FROM idempotency_requests
                    WHERE idempotency_key = ?
                    """,
                    (idempotency_key,),
                ).fetchone()

                if existing is not None:
                    if existing["request_sha256"] != fingerprint:
                        raise IdempotencyConflictError(
                            "Clé réutilisée avec des "
                            "paramètres différents"
                        )

                    return RegistrationResult(
                        existing["job_id"],
                        False,
                    )

                # Nouvelle demande : enregistrer le job.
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
                    None,
                    None,
                    None,
                ))

                # Associer la clé au job dans la même transaction.
                connection.execute("""
                    INSERT INTO idempotency_requests (
                        idempotency_key,
                        request_sha256,
                        job_id
                    )
                    VALUES (?, ?, ?)
                """, (
                    idempotency_key,
                    fingerprint,
                    job.job_id,
                ))

        return RegistrationResult(job.job_id, True)

    def discard_unstarted(
        self,
        idempotency_key: str,
        job_id: str,
    ) -> bool:
        """Supprimer une réservation refusée avant son exécution."""

        with closing(self._connect()) as connection:
            with connection:
                connection.execute("BEGIN IMMEDIATE")

                row = connection.execute("""
                    SELECT r.job_id, j.status
                    FROM idempotency_requests AS r
                    JOIN jobs AS j
                      ON j.job_id = r.job_id
                    WHERE r.idempotency_key = ?
                """, (idempotency_key,)).fetchone()

                if (
                    row is None
                    or row["job_id"] != job_id
                    or row["status"] != "queued"
                ):
                    return False

                connection.execute("""
                    DELETE FROM idempotency_requests
                    WHERE idempotency_key = ?
                      AND job_id = ?
                """, (idempotency_key, job_id))

                deleted = connection.execute("""
                    DELETE FROM jobs
                    WHERE job_id = ?
                      AND status = 'queued'
                """, (job_id,)).rowcount

                if deleted != 1:
                    raise RuntimeError(
                        "Nettoyage transactionnel incohérent"
                    )

                return True

    def count(self) -> int:
        """Compter les clés enregistrées."""

        with closing(self._connect()) as connection:
            return connection.execute(
                "SELECT COUNT(*) FROM idempotency_requests"
            ).fetchone()[0]


def main() -> None:
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--db",
        type=Path,
        default=Path(
            "data/lab3/idempotency_demo.sqlite3"
        ),
    )

    args = parser.parse_args()

    registry = SQLiteIdempotencyRegistry(args.db)

    def make_demo_job(job_id: str) -> AnalysisJob:
        return AnalysisJob(
            job_id=job_id,
            submission_id="demo-sub-001",
            submission_hash="demo-hash-001",
            analyzer_id="token-ast",
            config_hash="config-v1",
        )

    first = registry.register(
        "demo-request-001",
        make_demo_job("demo-job-001"),
    )

    second = registry.register(
        "demo-request-001",
        make_demo_job("demo-job-999"),
    )

    print(
        f"Première demande : "
        f"job={first.job_id}, créé={first.created}"
    )

    print(
        f"Demande répétée : "
        f"job={second.job_id}, créé={second.created}"
    )

    print(
        f"Clés enregistrées : {registry.count()}"
    )

    print(f"Base SQLite : {args.db}")


if __name__ == "__main__":
    main()
