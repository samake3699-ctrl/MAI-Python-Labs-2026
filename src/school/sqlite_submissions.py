
"""Stockage permanent des soumissions du Lab 1 dans SQLite."""

from __future__ import annotations

import argparse
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict
from pathlib import Path

from .hashing import submission_hash
from .models import Submission
from .parser import parse_submission, read_jsonl
from .validation import validate_submission


class SQLiteSubmissionRepository:
    """Conserver les soumissions sans modifier leur version initiale."""

    def __init__(self, database_path: str | Path):
        self.path = Path(database_path)

        if str(self.path) == ":memory:":
            raise ValueError(
                "Cette étape nécessite un fichier SQLite"
            )

        self.path.parent.mkdir(parents=True, exist_ok=True)

        with closing(self._connect()) as connection:
            with connection:
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS submissions (
                        submission_id TEXT PRIMARY KEY,
                        content_hash TEXT NOT NULL,
                        payload_json TEXT NOT NULL,
                        stored_at TEXT NOT NULL
                            DEFAULT CURRENT_TIMESTAMP
                    )
                """)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.path,
            timeout=5,
        )
        connection.row_factory = sqlite3.Row
        return connection

    def add(self, submission: Submission) -> str:
        """Accepter, reconnaître un doublon ou signaler un conflit."""

        errors = validate_submission(submission)

        if errors:
            details = ", ".join(
                f"{item.field}: {item.code}"
                for item in errors
            )
            raise ValueError(
                f"Soumission invalide : {details}"
            )

        payload = asdict(submission)
        payload["submitted_at"] = (
            submission.submitted_at.isoformat()
        )

        serialized = json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )

        digest = submission_hash(submission)

        with closing(self._connect()) as connection:
            with connection:
                cursor = connection.execute("""
                    INSERT OR IGNORE INTO submissions (
                        submission_id,
                        content_hash,
                        payload_json
                    )
                    VALUES (?, ?, ?)
                """, (
                    submission.submission_id,
                    digest,
                    serialized,
                ))

                if cursor.rowcount == 1:
                    return "accepted"

                existing = connection.execute(
                    """
                    SELECT content_hash
                    FROM submissions
                    WHERE submission_id = ?
                    """,
                    (submission.submission_id,),
                ).fetchone()

                if existing["content_hash"] == digest:
                    return "duplicate"

                return "conflict"

    def get(self, submission_id: str) -> Submission | None:
        """Retrouver la soumission originale."""

        with closing(self._connect()) as connection:
            row = connection.execute(
                """
                SELECT payload_json
                FROM submissions
                WHERE submission_id = ?
                """,
                (submission_id,),
            ).fetchone()

        if row is None:
            return None

        return parse_submission(
            json.loads(row["payload_json"])
        )

    def get_hash(self, submission_id: str) -> str | None:
        """Retrouver l'empreinte de la soumission."""

        with closing(self._connect()) as connection:
            row = connection.execute(
                """
                SELECT content_hash
                FROM submissions
                WHERE submission_id = ?
                """,
                (submission_id,),
            ).fetchone()

        return row["content_hash"] if row else None

    def count(self) -> int:
        """Compter les soumissions enregistrées."""

        with closing(self._connect()) as connection:
            return connection.execute(
                "SELECT COUNT(*) FROM submissions"
            ).fetchone()[0]


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Importer des soumissions dans SQLite"
    )

    parser.add_argument(
        "--db",
        type=Path,
        default=Path("data/lab3/jobs.sqlite3"),
    )

    parser.add_argument(
        "--source",
        type=Path,
        default=Path("submissions.jsonl"),
    )

    args = parser.parse_args()

    repository = SQLiteSubmissionRepository(args.db)

    records, errors = read_jsonl(str(args.source))

    counts = {
        "accepted": 0,
        "duplicate": 0,
        "conflict": 0,
        "invalid": len(errors),
    }

    for line_number, data in records:
        try:
            submission = parse_submission(data)
            result = repository.add(submission)
            counts[result] += 1

        except (TypeError, ValueError, AttributeError) as error:
            counts["invalid"] += 1
            print(f"Ligne {line_number} : {error}")

    print(
        " | ".join(
            f"{key}={value}"
            for key, value in counts.items()
        )
    )

    print(
        f"Soumissions sauvegardées : {repository.count()}"
    )

    print(f"Base SQLite : {args.db}")


if __name__ == "__main__":
    main()
