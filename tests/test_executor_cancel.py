
"""Управление временем выполнения и остановкой операций."""

import threading
import unittest
from concurrent.futures import CancelledError

from src.school.executor import BoundedJobExecutor
from src.school.jobs import AnalysisJob, JobStatus


def make_job(number):
    return AnalysisJob(
        job_id=f"job-{number}",
        submission_id=f"sub-{number}",
        submission_hash=f"hash-{number}",
        analyzer_id="test",
        config_hash="config-1",
    )


class TestCancellation(unittest.TestCase):

    def test_cancel_queued_job(self):
        started = threading.Event()
        release = threading.Event()

        def slow():
            started.set()
            release.wait(timeout=5)
            return "done"

        with BoundedJobExecutor(1, 1) as executor:
            first = executor.submit(make_job(1), slow)

            try:
                self.assertTrue(started.wait(timeout=5))

                queued_job = make_job(2)
                second = executor.submit(
                    queued_job, lambda: "result"
                )

                self.assertTrue(executor.cancel("job-2"))

                self.assertEqual(
                    queued_job.status,
                    JobStatus.CANCELLED,
                )

                self.assertTrue(second.cancelled())

                with self.assertRaises(CancelledError):
                    second.result(timeout=5)

            finally:
                release.set()

            self.assertEqual(first.result(timeout=5), "done")

    def test_running_job_cannot_be_cancelled(self):
        started = threading.Event()
        release = threading.Event()

        def slow():
            started.set()
            release.wait(timeout=5)
            return 42

        with BoundedJobExecutor(1, 0) as executor:
            job = make_job(1)
            future = executor.submit(job, slow)

            try:
                self.assertTrue(started.wait(timeout=5))
                self.assertFalse(executor.cancel("job-1"))
                self.assertEqual(job.status, JobStatus.RUNNING)
            finally:
                release.set()

            self.assertEqual(future.result(timeout=5), 42)
            self.assertEqual(job.status, JobStatus.SUCCEEDED)

    def test_cancel_releases_queue_capacity(self):
        started = threading.Event()
        release = threading.Event()

        def slow():
            started.set()
            release.wait(timeout=5)
            return 1

        with BoundedJobExecutor(1, 1) as executor:
            first = executor.submit(make_job(1), slow)

            try:
                self.assertTrue(started.wait(timeout=5))

                executor.submit(make_job(2), lambda: 2)

                self.assertTrue(executor.cancel("job-2"))

                # Пояснение к реализации компонента.
                third = executor.submit(
                    make_job(3), lambda: 3
                )
            finally:
                release.set()

            self.assertEqual(first.result(timeout=5), 1)
            self.assertEqual(third.result(timeout=5), 3)

    def test_unknown_and_completed_jobs(self):
        with BoundedJobExecutor(1, 1) as executor:
            with self.assertRaises(KeyError):
                executor.cancel("unknown")

            job = make_job(1)
            future = executor.submit(job, lambda: "OK")

            self.assertEqual(future.result(timeout=5), "OK")
            self.assertFalse(executor.cancel("job-1"))
            self.assertEqual(job.status, JobStatus.SUCCEEDED)


if __name__ == "__main__":
    unittest.main()
