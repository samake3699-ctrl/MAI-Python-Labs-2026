
"""Tests de l'historique SQLite des tentatives (Lab 4)."""

import sqlite3
import tempfile
import unittest

from pathlib import Path

from src.school.jobs import AnalysisJob
from src.school.sqlite_jobs import SQLiteJobRepository
from src.school.sqlite_attempts import SQLiteAttemptRepository


class TestSQLiteAttempts(unittest.TestCase):

    def setUp(self):
        # Créer une base temporaire pour chaque test.
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = Path(self.temp_dir.name) / "test.sqlite3"

        # Créer la table jobs.
        self.jobs = SQLiteJobRepository(self.database)

        # Ajouter une tâche qui sera utilisée
        # pour tester ses différentes tentatives.
        self.jobs.add(
            AnalysisJob(
                job_id="job-001",
                submission_id="sub-001",
                submission_hash="hash-001",
                analyzer_id="length",
                config_hash="config-v1",
            )
        )

        self.attempts = SQLiteAttemptRepository(
            self.database
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_start_attempt(self):
        self.attempts.start(
            "job-001", 1, "corr-001", "1.0"
        )

        history = self.attempts.list_for_job("job-001")

        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["status"], "running")
        self.assertEqual(history[0]["attempt_no"], 1)

    def test_finish_success(self):
        self.attempts.start(
            "job-001", 1, "corr-001", "1.0"
        )

        self.attempts.finish(
            "job-001", 1, "succeeded", 125.0
        )

        history = self.attempts.list_for_job("job-001")

        self.assertEqual(history[0]["status"], "succeeded")
        self.assertEqual(history[0]["duration_ms"], 125.0)
        self.assertIsNotNone(history[0]["finished_at"])

    def test_multiple_attempts(self):
        # Première tentative : échec.
        self.attempts.start(
            "job-001", 1, "corr-001", "1.0"
        )

        self.attempts.finish(
            "job-001", 1, "failed", 50.0, "DB_BUSY"
        )

        # Deuxième tentative : réussite.
        self.attempts.start(
            "job-001", 2, "corr-001", "1.0"
        )

        self.attempts.finish(
            "job-001", 2, "succeeded", 80.0
        )

        history = self.attempts.list_for_job("job-001")

        self.assertEqual(len(history), 2)
        self.assertEqual(history[0]["status"], "failed")
        self.assertEqual(history[0]["error_code"], "DB_BUSY")
        self.assertEqual(history[1]["status"], "succeeded")

    def test_duplicate_attempt_is_rejected(self):
        self.attempts.start(
            "job-001", 1, "corr-001", "1.0"
        )

        with self.assertRaises(sqlite3.IntegrityError):
            self.attempts.start(
                "job-001", 1, "corr-001", "1.0"
            )

        self.assertEqual(
            self.attempts.count_for_job("job-001"), 1
        )

    def test_finished_attempt_cannot_be_overwritten(self):
        self.attempts.start(
            "job-001", 1, "corr-001", "1.0"
        )

        self.attempts.finish(
            "job-001", 1, "succeeded", 100.0
        )

        with self.assertRaises(ValueError):
            self.attempts.finish(
                "job-001", 1, "failed", 200.0, "ERROR"
            )

        history = self.attempts.list_for_job("job-001")

        self.assertEqual(history[0]["status"], "succeeded")

    def test_history_survives_repository_restart(self):
        self.attempts.start(
            "job-001", 1, "corr-001", "1.0"
        )

        self.attempts.finish(
            "job-001", 1, "failed", 30.0, "DB_BUSY"
        )

        # Recréer le dépôt pour simuler une nouvelle session.
        reopened = SQLiteAttemptRepository(self.database)

        history = reopened.list_for_job("job-001")

        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["error_code"], "DB_BUSY")


if __name__ == "__main__":
    unittest.main()
