
"""Работа с постоянным хранилищем SQLite и согласованностью данных."""

import io
import json
import sqlite3
import tempfile
import unittest

from contextlib import closing, redirect_stdout
from pathlib import Path

from src.school.sqlite_backup import (
    backup_sqlite,
    restore_sqlite,
    verify_database,
    main,
)


class TestSQLiteBackup(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        root = Path(self.temp_dir.name)

        self.database = root / "original.sqlite3"
        self.backup = root / "backup.sqlite3"
        self.restored = root / "restored.sqlite3"

        # Работа с постоянным хранилищем SQLite и согласованностью данных.
        with closing(sqlite3.connect(self.database)) as conn:
            with conn:
                conn.execute("""
                    CREATE TABLE example (
                        id INTEGER PRIMARY KEY,
                        value TEXT NOT NULL
                    )
                """)

                conn.execute(
                    "INSERT INTO example (value) VALUES (?)",
                    ("test-lab4",),
                )

    def test_backup_and_restore(self):
        backup_sqlite(self.database, self.backup)
        restore_sqlite(self.backup, self.restored)

        self.assertTrue(
            verify_database(self.restored)
        )

        # Пояснение к реализации компонента.
        with closing(sqlite3.connect(self.restored)) as conn:
            value = conn.execute(
                "SELECT value FROM example"
            ).fetchone()[0]

        self.assertEqual(value, "test-lab4")

    def test_backup_cannot_overwrite(self):
        backup_sqlite(self.database, self.backup)

        with self.assertRaises(FileExistsError):
            backup_sqlite(self.database, self.backup)

    def test_restore_cannot_overwrite(self):
        backup_sqlite(self.database, self.backup)

        # Пояснение к реализации компонента.
        # Работа с постоянным хранилищем SQLite и согласованностью данных.
        self.restored.touch()

        with self.assertRaises(FileExistsError):
            restore_sqlite(self.backup, self.restored)

    def test_missing_source(self):
        missing = (
            self.database.parent / "missing.sqlite3"
        )

        with self.assertRaises(FileNotFoundError):
            backup_sqlite(missing, self.backup)

    def test_invalid_sqlite_file(self):
        invalid = (
            self.database.parent / "invalid.sqlite3"
        )

        invalid.write_bytes(b"not a sqlite database")

        with self.assertRaises(sqlite3.DatabaseError):
            verify_database(invalid)

    def test_cli_verification(self):
        output = io.StringIO()

        with redirect_stdout(output):
            code = main([
                "verify",
                "--db",
                str(self.database),
            ])

        self.assertEqual(code, 0)

        result = json.loads(output.getvalue())

        self.assertEqual(result["integrity"], "ok")
        self.assertEqual(result["command"], "verify")


if __name__ == "__main__":
    unittest.main()
