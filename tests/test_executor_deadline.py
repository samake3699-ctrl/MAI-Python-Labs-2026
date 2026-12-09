"""Test des vraies deadlines coopératives distinctes du wait(timeout)."""

import threading
import unittest

from src.school.executor import AnalysisTimedOut, BoundedJobExecutor
from src.school.jobs import AnalysisJob, JobStatus


def make_job(number: int) -> AnalysisJob:
    return AnalysisJob(
        job_id=f"deadline-job-{number}",
        submission_id=f"deadline-sub-{number}",
        submission_hash=f"deadline-hash-{number}",
        analyzer_id="deadline-test",
        config_hash="config-v1",
    )


class TestCooperativeDeadline(unittest.TestCase):
    def test_deadline_leads_to_timed_out_status(self):
        job = make_job(1)

        def cooperative(token):
            self.assertTrue(token.wait_for_stop(3))
            token.checkpoint()
            return "impossible"

        with BoundedJobExecutor(1, 0) as executor:
            future = executor.submit_cooperative(
                job, cooperative, timeout_seconds=0.03
            )
            with self.assertRaises(AnalysisTimedOut):
                future.result(timeout=3)

        self.assertEqual(job.status, JobStatus.TIMED_OUT)
        self.assertIsNotNone(job.finished_at)
        self.assertEqual(job.error, "ANALYSIS_TIMED_OUT")

    def test_fast_execution_still_succeeds(self):
        job = make_job(2)
        with BoundedJobExecutor(1, 0) as executor:
            future = executor.submit_cooperative(
                job, lambda token: 42, timeout_seconds=3
            )
            self.assertEqual(future.result(timeout=3), 42)
        self.assertEqual(job.status, JobStatus.SUCCEEDED)

    def test_invalid_deadlines_rejected(self):
        with BoundedJobExecutor(1, 0) as executor:
            for i, bad in enumerate((0, -1, True, float("nan"), float("inf"))):
                with self.subTest(value=bad):
                    with self.assertRaises(ValueError):
                        executor.submit_cooperative(
                            make_job(10 + i), lambda token: 2,
                            timeout_seconds=bad,
                        )

    def test_deadline_starts_after_queued_job_begins(self):
        started = threading.Event()
        unblock = threading.Event()
        first = make_job(30)
        waiting = make_job(31)

        def occupied():
            started.set()
            if not unblock.wait(3):
                raise RuntimeError("Blocker test not released")
            return "first"

        with BoundedJobExecutor(1, 1) as executor:
            first_future = executor.submit(first, occupied)
            try:
                self.assertTrue(started.wait(3))
                waiting_future = executor.submit_cooperative(
                    waiting, lambda token: "second", timeout_seconds=0.03
                )
                with self.assertRaises(TimeoutError):
                    waiting_future.result(timeout=0.08)
                self.assertEqual(waiting.status, JobStatus.QUEUED)
            finally:
                unblock.set()

            self.assertEqual(first_future.result(timeout=3), "first")
            self.assertEqual(waiting_future.result(timeout=3), "second")
            self.assertEqual(waiting.status, JobStatus.SUCCEEDED)


if __name__ == "__main__":
    unittest.main()
