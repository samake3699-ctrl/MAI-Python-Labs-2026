
"""Tests de récupération des tentatives interrompues (Lab 4)."""

import tempfile
import unittest
from pathlib import Path

from src.school.jobs import AnalysisJob, JobStatus
from src.school.sqlite_jobs import SQLiteJobRepository
from src.school.sqlite_attempts import SQLiteAttemptRepository
from src.school.lab4_recovery import recover_lab4_pipeline


class TestLab4Recovery(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = Path(self.temp_dir.name) / "recovery.sqlite3"

        self.jobs = SQLiteJobRepository(self.database)
        self.attempts = SQLiteAttemptRepository(self.database)

    def tearDown(self):
        self.temp_dir.cleanup()

    def create_job(self, job_id, running=True):
        job = AnalysisJob(
            job_id=job_id,
            submission_id=f"sub-{job_id}",
            submission_hash=f"hash-{job_id}",
            analyzer_id="demo",
            config_hash="config-v1",
        )

        self.jobs.add(job)

        if running:
            job.transition(JobStatus.RUNNING)
            self.jobs.update_status(job)

        return job

    def test_interrupted_running_attempt(self):
        """Une tentative active est marquée interrompue."""

        self.create_job("job-001")

        self.attempts.start(
            "job-001", 1, "corr-001", "1.0"
        )

        result = recover_lab4_pipeline(self.database)

        self.assertEqual(result["attempts_interrupted"], 1)
        self.assertEqual(result["running_recovered"], 1)

        saved = self.jobs.get("job-001")
        self.assertEqual(saved.status, JobStatus.FAILED)

        history = self.attempts.list_for_job("job-001")

        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["status"], "interrupted")
        self.assertEqual(
            history[0]["error_code"],
            "PROCESS_INTERRUPTED",
        )

    def test_previous_attempts_are_preserved(self):
        """Les anciennes tentatives ne sont pas écrasées."""

        self.create_job("job-002")

        # Première tentative : échec temporaire.
        self.attempts.start(
            "job-002", 1, "corr-002", "1.0"
        )

        self.attempts.finish(
            "job-002", 1, "failed", 50.0, "DB_BUSY"
        )

        # Deuxième tentative : interruption.
        self.attempts.start(
            "job-002", 2, "corr-002", "1.0"
        )

        recover_lab4_pipeline(self.database)

        history = self.attempts.list_for_job("job-002")

        self.assertEqual(len(history), 2)

        self.assertEqual(
            [item["status"] for item in history],
            ["failed", "interrupted"],
        )

        self.assertEqual(
            history[0]["error_code"],
            "DB_BUSY",
        )

        self.assertEqual(
            history[1]["error_code"],
            "PROCESS_INTERRUPTED",
        )

    def test_recovery_is_idempotent(self):
        """Un deuxième redémarrage ne change plus l'historique."""

        self.create_job("job-003", running=True)
        self.create_job("job-004", running=False)

        self.attempts.start(
            "job-003", 1, "corr-003", "1.0"
        )

        first = recover_lab4_pipeline(self.database)

        self.assertEqual(first["attempts_interrupted"], 1)
        self.assertEqual(first["running_recovered"], 1)
        self.assertEqual(first["queued_recovered"], 1)

        history_before = self.attempts.list_for_job(
            "job-003"
        )

        # Simuler un deuxième redémarrage.
        second = recover_lab4_pipeline(self.database)

        self.assertEqual(second["attempts_interrupted"], 0)
        self.assertEqual(second["running_recovered"], 0)
        self.assertEqual(second["queued_recovered"], 0)

        history_after = self.attempts.list_for_job(
            "job-003"
        )

        self.assertEqual(history_before, history_after)

        self.assertEqual(
            self.jobs.get("job-004").status,
            JobStatus.FAILED,
        )


if __name__ == "__main__":
    unittest.main()
