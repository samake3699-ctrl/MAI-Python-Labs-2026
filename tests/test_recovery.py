
"""Tests de récupération des tâches après interruption."""

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from src.school.jobs import AnalysisJob, JobStatus
from src.school.recovery import recover_interrupted_jobs
from src.school.sqlite_jobs import SQLiteJobRepository


def make_job(number):
    return AnalysisJob(
        job_id=f"recovery-job-{number}",
        submission_id=f"sub-{number}",
        submission_hash=f"hash-{number}",
        analyzer_id="test",
        config_hash="config-v1",
    )


class TestRecovery(unittest.TestCase):

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)

        self.path = Path(
            temporary.name
        ) / "jobs.sqlite3"

        self.repo = SQLiteJobRepository(self.path)

    def test_running_becomes_failed_with_explanation(self):
        job = make_job(1)
        self.repo.add(job)

        job.transition(JobStatus.RUNNING)
        self.repo.update_status(job)

        original_start = job.started_at

        result = recover_interrupted_jobs(self.path)

        self.assertEqual(
            result["running_recovered"],
            1,
        )

        saved = self.repo.get(job.job_id)

        self.assertEqual(
            saved.status,
            JobStatus.FAILED,
        )

        self.assertEqual(
            saved.started_at,
            original_start,
        )

        self.assertIsNotNone(saved.finished_at)
        self.assertIn("résultat inconnu", saved.error)

    def test_queued_is_not_automatically_restarted(self):
        self.repo.add(make_job(2))

        result = recover_interrupted_jobs(self.path)
        saved = self.repo.get("recovery-job-2")

        self.assertEqual(
            result["queued_recovered"],
            1,
        )

        self.assertEqual(saved.status, JobStatus.FAILED)
        self.assertIsNone(saved.started_at)
        self.assertIn("jamais exécutée", saved.error)

    def test_terminal_statuses_are_preserved(self):
        statuses = (
            JobStatus.CANCELLED,
            JobStatus.FAILED,
            JobStatus.TIMED_OUT,
            JobStatus.SUCCEEDED,
        )

        for number, status in enumerate(
            statuses, start=3
        ):
            job = make_job(number)
            self.repo.add(job)

            job.transition(JobStatus.RUNNING)
            job.transition(status)
            self.repo.update_status(job)

        result = recover_interrupted_jobs(self.path)

        self.assertEqual(
            result,
            {
                "running_recovered": 0,
                "queued_recovered": 0,
            },
        )

        for number, status in enumerate(
            statuses, start=3
        ):
            self.assertEqual(
                self.repo.get(
                    f"recovery-job-{number}"
                ).status,
                status,
            )

    def test_recovery_is_idempotent(self):
        self.repo.add(make_job(7))

        first = recover_interrupted_jobs(self.path)
        second = recover_interrupted_jobs(self.path)

        reopened = SQLiteJobRepository(self.path)

        self.assertEqual(first["queued_recovered"], 1)

        self.assertEqual(
            second,
            {
                "running_recovered": 0,
                "queued_recovered": 0,
            },
        )

        self.assertEqual(
            reopened.get("recovery-job-7").status,
            JobStatus.FAILED,
        )

    def test_failure_rolls_back_all_changes(self):
        running = make_job(8)

        self.repo.add(running)
        running.transition(JobStatus.RUNNING)
        self.repo.update_status(running)

        self.repo.add(make_job(9))

        with closing(
            sqlite3.connect(self.path)
        ) as connection:
            with connection:
                connection.execute("""
                    CREATE TRIGGER reject_queued_recovery
                    BEFORE UPDATE OF status ON jobs
                    WHEN OLD.status = 'queued'
                     AND NEW.status = 'failed'
                    BEGIN
                        SELECT RAISE(
                            ABORT,
                            'simulated recovery failure'
                        );
                    END
                """)

        with self.assertRaises(
            sqlite3.IntegrityError
        ):
            recover_interrupted_jobs(self.path)

        self.assertEqual(
            self.repo.get(running.job_id).status,
            JobStatus.RUNNING,
        )

        self.assertEqual(
            self.repo.get("recovery-job-9").status,
            JobStatus.QUEUED,
        )

    def test_report_conflict_is_detected(self):
        job = make_job(10)

        self.repo.add(job)
        job.transition(JobStatus.RUNNING)
        self.repo.update_status(job)

        with closing(
            sqlite3.connect(self.path)
        ) as connection:
            with connection:
                connection.execute("""
                    CREATE TABLE analysis_reports (
                        job_id TEXT PRIMARY KEY
                    )
                """)

                connection.execute(
                    "INSERT INTO analysis_reports "
                    "(job_id) VALUES (?)",
                    (job.job_id,),
                )

        with self.assertRaisesRegex(
            RuntimeError,
            "Rapport présent",
        ):
            recover_interrupted_jobs(self.path)

        self.assertEqual(
            self.repo.get(job.job_id).status,
            JobStatus.RUNNING,
        )


if __name__ == "__main__":
    unittest.main()
