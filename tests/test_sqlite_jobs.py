
"""Работа с постоянным хранилищем SQLite и согласованностью данных."""

import sqlite3
import tempfile
import unittest
from pathlib import Path

from src.school.jobs import AnalysisJob, JobStatus
from src.school.sqlite_jobs import SQLiteJobRepository


def new_job(number=1):
    return AnalysisJob(
        job_id=f"job-{number}",
        submission_id=f"sub-{number}",
        submission_hash=f"hash-{number}",
        analyzer_id="length",
        config_hash="config-1",
    )


class TestSQLiteJobRepository(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.path = Path(temp.name) / "school.sqlite3"
        self.repo = SQLiteJobRepository(self.path)

    def test_new_job_is_saved(self):
        job = new_job()
        self.repo.add(job)

        saved = self.repo.get(job.job_id)

        self.assertEqual(saved.status, JobStatus.QUEUED)
        self.assertEqual(saved.submission_hash, "hash-1")
        self.assertEqual(saved.attempt_no, 1)
        self.assertIsNotNone(saved.created_at.tzinfo)

    def test_read_after_reopening_database(self):
        self.repo.add(new_job())

        reopened = SQLiteJobRepository(self.path)

        self.assertEqual(
            reopened.get("job-1").job_id,
            "job-1",
        )
        self.assertEqual(reopened.count(), 1)

    def test_running_and_finished_status_persist(self):
        job = new_job()
        self.repo.add(job)

        job.transition(JobStatus.RUNNING)
        self.repo.update_status(job)

        running = SQLiteJobRepository(
            self.path
        ).get(job.job_id)

        self.assertEqual(
            running.status,
            JobStatus.RUNNING,
        )
        self.assertIsNotNone(running.started_at)

        job.transition(
            JobStatus.FAILED,
            error="Ошибка теста",
        )
        self.repo.update_status(job)

        failed = SQLiteJobRepository(
            self.path
        ).get(job.job_id)

        self.assertEqual(failed.status, JobStatus.FAILED)
        self.assertEqual(failed.error, "Ошибка теста")
        self.assertIsNotNone(failed.finished_at)

    def test_duplicate_identifier_is_rejected(self):
        self.repo.add(new_job())

        with self.assertRaises(sqlite3.IntegrityError):
            self.repo.add(new_job())

        self.assertEqual(self.repo.count(), 1)

    def test_unknown_job(self):
        self.assertIsNone(self.repo.get("unknown"))

        with self.assertRaises(KeyError):
            self.repo.update_status(new_job())

    def test_update_does_not_change_original_identifiers(self):
        job = new_job()
        self.repo.add(job)

        job.submission_id = "changed-locally"
        job.transition(JobStatus.RUNNING)

        self.repo.update_status(job)

        self.assertEqual(
            self.repo.get(job.job_id).submission_id,
            "sub-1",
        )

    def test_multiple_jobs_and_count(self):
        for index in range(1, 4):
            self.repo.add(new_job(index))

        self.assertEqual(self.repo.count(), 3)

        self.assertEqual(
            self.repo.get("job-3").analyzer_id,
            "length",
        )


if __name__ == "__main__":
    unittest.main()
