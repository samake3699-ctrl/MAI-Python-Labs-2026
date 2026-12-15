
"""Работа с постоянным хранилищем SQLite и согласованностью данных."""

import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from src.school.jobs import AnalysisJob, JobStatus
from src.school.persistent_pipeline import (
    PersistentAnalysisService,
)
from src.school.sqlite_jobs import SQLiteJobRepository
from src.school.sqlite_reports import SQLiteReportRepository
from src.school.state_integrity import SQLiteStateInspector


def make_job(number):
    return AnalysisJob(
        job_id=f"state-{number}",
        submission_id=f"sub-{number}",
        submission_hash=f"hash-{number}",
        analyzer_id="demo",
        config_hash="config-v1",
    )


class TestStateIntegrity(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.path = Path(temp.name) / "lab3.sqlite3"

        self.jobs = SQLiteJobRepository(self.path)
        self.reports = SQLiteReportRepository(self.path)
        self.inspector = SQLiteStateInspector(self.path)

    def test_empty_database_is_consistent(self):
        result = self.inspector.audit()

        self.assertTrue(result["consistent"])
        self.assertEqual(result["jobs"], 0)
        self.assertEqual(result["reports"], 0)

    def test_valid_running_and_succeeded_jobs(self):
        running = make_job(1)
        successful = make_job(2)

        self.jobs.add(running)
        self.jobs.add(successful)

        running.transition(JobStatus.RUNNING)
        successful.transition(JobStatus.RUNNING)

        self.jobs.update_status(running)
        self.jobs.update_status(successful)

        self.reports.complete_success(
            successful.job_id,
            {"score": 0.5},
        )

        result = self.inspector.audit()

        self.assertTrue(
            result["consistent"],
            result["problems"],
        )
        self.assertEqual(
            result["statuses"]["running"], 1
        )
        self.assertEqual(
            result["statuses"]["succeeded"], 1
        )
        self.assertEqual(result["reports"], 1)

        self.assertEqual(
            self.inspector.status("state-2"),
            JobStatus.SUCCEEDED,
        )

    def test_transition_from_terminal_is_refused(self):
        job = make_job(3)
        self.jobs.add(job)

        job.transition(JobStatus.RUNNING)
        self.jobs.update_status(job)

        job.transition(JobStatus.FAILED)
        self.jobs.update_status(job)

        with closing(sqlite3.connect(self.path)) as conn:
            with self.assertRaisesRegex(
                sqlite3.IntegrityError,
                "invalid job",
            ):
                with conn:
                    conn.execute(
                        """
                        UPDATE jobs
                        SET status = 'running'
                        WHERE job_id = ?
                        """,
                        (job.job_id,),
                    )

        self.assertEqual(
            self.inspector.status(job.job_id),
            JobStatus.FAILED,
        )

    def test_queued_to_succeeded_is_refused(self):
        job = make_job(4)
        self.jobs.add(job)

        with closing(sqlite3.connect(self.path)) as conn:
            with self.assertRaises(
                sqlite3.IntegrityError
            ):
                with conn:
                    conn.execute(
                        """
                        UPDATE jobs
                        SET status = 'succeeded'
                        WHERE job_id = ?
                        """,
                        (job.job_id,),
                    )

        self.assertEqual(
            self.inspector.status(job.job_id),
            JobStatus.QUEUED,
        )

    def test_recovery_can_fail_queued_job(self):
        job = make_job(5)
        self.jobs.add(job)

        with closing(sqlite3.connect(self.path)) as conn:
            with conn:
                conn.execute(
                    """
                    UPDATE jobs
                    SET status = 'failed',
                        finished_at = ?
                    WHERE job_id = ?
                    """,
                    (
                        datetime.now(
                            timezone.utc
                        ).isoformat(),
                        job.job_id,
                    ),
                )

        self.assertTrue(
            self.inspector.audit()["consistent"]
        )

    def test_audit_detects_running_without_start_date(self):
        job = make_job(6)
        self.jobs.add(job)

        job.transition(JobStatus.RUNNING)
        self.jobs.update_status(job)

        with closing(sqlite3.connect(self.path)) as conn:
            with conn:
                conn.execute(
                    """
                    UPDATE jobs
                    SET started_at = NULL
                    WHERE job_id = ?
                    """,
                    (job.job_id,),
                )

        result = self.inspector.audit()

        self.assertFalse(result["consistent"])
        self.assertTrue(
            any(
                "RUNNING" in issue
                for issue in result["problems"]
            )
        )

    def test_audit_detects_terminal_without_finish_date(self):
        job = make_job(7)
        self.jobs.add(job)

        with closing(sqlite3.connect(self.path)) as conn:
            with conn:
                conn.execute(
                    """
                    UPDATE jobs
                    SET status = 'failed'
                    WHERE job_id = ?
                    """,
                    (job.job_id,),
                )

        result = self.inspector.audit()

        self.assertFalse(result["consistent"])
        self.assertTrue(
            any(
                "finished_at" in issue
                for issue in result["problems"]
            )
        )

    def test_service_installs_guard_automatically(self):
        second_path = (
            self.path.parent / "auto.sqlite3"
        )

        with PersistentAnalysisService(
            second_path
        ) as service:

            job = make_job(9)
            service.jobs.add(job)

            with closing(
                sqlite3.connect(second_path)
            ) as connection:
                with self.assertRaises(
                    sqlite3.IntegrityError
                ):
                    with connection:
                        connection.execute(
                            """
                            UPDATE jobs
                            SET status = 'succeeded'
                            WHERE job_id = ?
                            """,
                            (job.job_id,),
                        )

            self.assertTrue(
                service.state_inspector.audit()[
                    "consistent"
                ]
            )

    def test_status_unknown_and_reopen(self):
        self.assertIsNone(
            self.inspector.status("missing")
        )

        job = make_job(8)
        self.jobs.add(job)

        reopened = SQLiteStateInspector(self.path)

        self.assertEqual(
            reopened.status(job.job_id),
            JobStatus.QUEUED,
        )

        self.assertTrue(
            reopened.audit()["consistent"]
        )


if __name__ == "__main__":
    unittest.main()
