
"""Управление временем выполнения и остановкой операций."""

import threading
import unittest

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


class TestExecutorTimeout(unittest.TestCase):

    def test_fast_job(self):
        with BoundedJobExecutor(1, 1) as executor:
            job = make_job(1)
            executor.submit(job, lambda: 42)

            result = executor.wait("job-1", 5)

            self.assertEqual(result, 42)
            self.assertEqual(
                job.status, JobStatus.SUCCEEDED
            )

    def test_timeout_does_not_kill_running_job(self):
        started = threading.Event()
        release = threading.Event()

        def slow():
            started.set()
            release.wait(timeout=5)
            return "termine"

        with BoundedJobExecutor(1, 0) as executor:
            job = make_job(2)
            future = executor.submit(job, slow)

            try:
                self.assertTrue(started.wait(timeout=5))

                with self.assertRaises(TimeoutError):
                    executor.wait("job-2", 0.01)

                # Управление временем выполнения и остановкой операций.
                self.assertEqual(
                    job.status, JobStatus.RUNNING
                )
                self.assertFalse(future.done())

            finally:
                release.set()

            self.assertEqual(
                executor.wait("job-2", 5),
                "termine",
            )

            self.assertEqual(
                job.status, JobStatus.SUCCEEDED
            )

    def test_timeout_while_queued(self):
        started = threading.Event()
        release = threading.Event()

        def slow():
            started.set()
            release.wait(timeout=5)
            return 1

        with BoundedJobExecutor(1, 1) as executor:
            executor.submit(make_job(3), slow)

            try:
                self.assertTrue(started.wait(timeout=5))

                queued = make_job(4)
                executor.submit(queued, lambda: 2)

                with self.assertRaises(TimeoutError):
                    executor.wait("job-4", 0.01)

                self.assertEqual(
                    queued.status, JobStatus.QUEUED
                )

            finally:
                release.set()

            self.assertEqual(
                executor.wait("job-4", 5), 2
            )

    def test_unknown_job(self):
        with BoundedJobExecutor(1, 1) as executor:
            with self.assertRaises(KeyError):
                executor.wait("unknown", 1)

    def test_invalid_timeout(self):
        with BoundedJobExecutor(1, 1) as executor:
            for value in (0, -1, True, float("nan")):
                with self.subTest(value=value):
                    with self.assertRaises(ValueError):
                        executor.wait("job-1", value)


if __name__ == "__main__":
    unittest.main()
