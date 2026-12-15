
"""Работа с постоянным хранилищем SQLite и согласованностью данных."""

import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing

from src.school.jobs import AnalysisJob, JobStatus
from src.school.sqlite_jobs import SQLiteJobRepository
from src.school.sqlite_reports import SQLiteReportRepository


def make_job(job_id="job-1"):
    return AnalysisJob(
        job_id=job_id,
        submission_id="sub-1",
        submission_hash="hash-1",
        analyzer_id="token-ast",
        config_hash="config-v1",
    )


class TestSQLiteReports(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.path = Path(temp.name) / "lab3.sqlite3"

        self.jobs = SQLiteJobRepository(self.path)
        self.reports = SQLiteReportRepository(self.path)

    def running_job(self):
        job = make_job()

        self.jobs.add(job)
        job.transition(JobStatus.RUNNING)
        self.jobs.update_status(job)

        return job

    def test_success_is_atomic_and_metadata_saved(self):
        job = self.running_job()

        self.reports.complete_success(
            job.job_id,
            {"similarity": 0.8},
        )

        self.assertEqual(
            self.jobs.get(job.job_id).status,
            JobStatus.SUCCEEDED,
        )

        self.assertIsNotNone(
            self.jobs.get(job.job_id).finished_at
        )

        report = self.reports.get(job.job_id)

        self.assertEqual(
            report["result"],
            {"similarity": 0.8},
        )

        self.assertEqual(
            report["submission_hash"],
            "hash-1",
        )

        self.assertEqual(
            report["analyzer_id"],
            "token-ast",
        )

        self.assertEqual(
            len(report["result_sha256"]),
            64,
        )

    def test_report_survives_reopen(self):
        self.running_job()

        self.reports.complete_success(
            "job-1",
            {"review_required": False},
        )

        reopened = SQLiteReportRepository(self.path)

        self.assertEqual(reopened.count(), 1)

        self.assertEqual(
            reopened.get("job-1")["result"],
            {"review_required": False},
        )

    def test_queued_job_cannot_succeed(self):
        self.jobs.add(make_job())

        with self.assertRaises(ValueError):
            self.reports.complete_success(
                "job-1",
                {"score": 0.5},
            )

        self.assertIsNone(
            self.reports.get("job-1")
        )

        self.assertEqual(
            self.jobs.get("job-1").status,
            JobStatus.QUEUED,
        )

    def test_unknown_job_refused(self):
        with self.assertRaises(KeyError):
            self.reports.complete_success(
                "missing",
                {"score": 0.5},
            )

        self.assertIsNone(
            self.reports.get("missing")
        )

    def test_second_report_does_not_overwrite_first(self):
        self.running_job()

        self.reports.complete_success(
            "job-1",
            {"score": 0.1},
        )

        with self.assertRaises(ValueError):
            self.reports.complete_success(
                "job-1",
                {"score": 0.9},
            )

        self.assertEqual(
            self.reports.get("job-1")["result"]["score"],
            0.1,
        )

    def test_invalid_json_leaves_job_running(self):
        self.running_job()

        with self.assertRaises((TypeError, ValueError)):
            self.reports.complete_success(
                "job-1",
                {"bad": object()},
            )

        self.assertEqual(self.reports.count(), 0)

        self.assertEqual(
            self.jobs.get("job-1").status,
            JobStatus.RUNNING,
        )

    def test_simulated_sqlite_failure_rolls_back(self):
        self.running_job()

        with closing(sqlite3.connect(self.path)) as connection:
            with connection:
                connection.execute("""
                    CREATE TRIGGER fail_report
                    BEFORE INSERT ON analysis_reports
                    BEGIN
                        SELECT RAISE(
                            ABORT, 'simulated failure'
                        );
                    END
                """)

        with self.assertRaises(sqlite3.IntegrityError):
            self.reports.complete_success(
                "job-1",
                {"score": 0.8},
            )

        self.assertEqual(self.reports.count(), 0)

        self.assertEqual(
            self.jobs.get("job-1").status,
            JobStatus.RUNNING,
        )

    def test_cannot_mark_succeeded_without_report(self):
        job = self.running_job()
        job.transition(JobStatus.SUCCEEDED)

        with self.assertRaises(sqlite3.IntegrityError):
            self.jobs.update_status(job)

        self.assertEqual(
            self.jobs.get("job-1").status,
            JobStatus.RUNNING,
        )

        self.assertIsNone(
            self.reports.get("job-1")
        )

    def test_report_is_immutable_by_normal_api(self):
        self.running_job()

        self.reports.complete_success(
            "job-1",
            {"score": 0.7},
        )

        report = self.reports.get("job-1")
        report["result"]["score"] = 999

        self.assertEqual(
            self.reports.get("job-1")["result"]["score"],
            0.7,
        )


if __name__ == "__main__":
    unittest.main()
