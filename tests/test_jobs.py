
import unittest

from src.school.jobs import AnalysisJob, JobStatus


def new_job():
    return AnalysisJob(
        job_id="job-001",
        submission_id="sub-001",
        submission_hash="hash-001",
        analyzer_id="length",
        config_hash="config-001",
    )


class TestAnalysisJob(unittest.TestCase):

    def test_initial_status(self):
        job = new_job()
        self.assertEqual(job.status, JobStatus.QUEUED)
        self.assertEqual(job.attempt_no, 1)
        self.assertIsNone(job.started_at)

    def test_successful_execution(self):
        job = new_job()
        job.transition(JobStatus.RUNNING)
        self.assertIsNotNone(job.started_at)

        job.transition(JobStatus.SUCCEEDED)
        self.assertIsNotNone(job.finished_at)

    def test_cancel_before_start(self):
        job = new_job()
        job.transition(JobStatus.CANCELLED)
        self.assertIsNone(job.started_at)
        self.assertEqual(job.status, JobStatus.CANCELLED)

    def test_cancel_during_execution(self):
        job = new_job()
        job.transition(JobStatus.RUNNING)
        job.transition(JobStatus.CANCELLED)
        self.assertEqual(job.status, JobStatus.CANCELLED)

    def test_timeout_and_error(self):
        job = new_job()
        job.transition(
            JobStatus.TIMED_OUT,
            error="Превышено время ожидания",
        ) if False else None

        job.transition(JobStatus.RUNNING)
        job.transition(
            JobStatus.TIMED_OUT,
            error="Превышено время ожидания",
        )
        self.assertEqual(job.error, "Превышено время ожидания")

    def test_terminal_state_cannot_restart(self):
        job = new_job()
        job.transition(JobStatus.RUNNING)
        job.transition(JobStatus.FAILED)

        with self.assertRaises(ValueError):
            job.transition(JobStatus.RUNNING)

    def test_invalid_job_data(self):
        with self.assertRaises(ValueError):
            AnalysisJob("", "sub", "hash", "length", "config")

        with self.assertRaises(ValueError):
            AnalysisJob(
                "j", "sub", "hash", "length", "config",
                attempt_no=0,
            )


if __name__ == "__main__":
    unittest.main()
