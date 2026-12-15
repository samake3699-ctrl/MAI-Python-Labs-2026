
"""Управление временем выполнения и остановкой операций."""

import threading
import unittest

from src.school.cancellation import (
    AnalysisCancelled,
    CancellationToken,
)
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


class TestCooperativeCancellation(unittest.TestCase):

    def test_token_checkpoint(self):
        token = CancellationToken()

        self.assertFalse(token.stop_requested)
        token.checkpoint()

        token.request_stop()

        self.assertTrue(token.stop_requested)

        with self.assertRaises(AnalysisCancelled):
            token.checkpoint()

    def test_success_without_stop(self):
        job = make_job(1)

        with BoundedJobExecutor(1, 0) as executor:
            future = executor.submit_cooperative(
                job,
                lambda token: 42,
            )

            self.assertEqual(
                future.result(timeout=5),
                42,
            )

            self.assertEqual(
                job.status,
                JobStatus.SUCCEEDED,
            )

            self.assertFalse(
                executor.request_stop(job.job_id)
            )

    def test_running_job_stops_cooperatively(self):
        started = threading.Event()
        release = threading.Event()

        def analyzer(token):
            started.set()

            if not release.wait(5):
                raise TimeoutError("Тест заблокирован")

            token.checkpoint()
            return 123

        job = make_job(2)

        with BoundedJobExecutor(1, 0) as executor:
            future = executor.submit_cooperative(
                job,
                analyzer,
            )

            try:
                self.assertTrue(started.wait(5))
                self.assertEqual(
                    job.status,
                    JobStatus.RUNNING,
                )

                self.assertTrue(
                    executor.request_stop(job.job_id)
                )
            finally:
                release.set()

            with self.assertRaises(AnalysisCancelled):
                future.result(timeout=5)

            self.assertEqual(
                job.status,
                JobStatus.CANCELLED,
            )
            self.assertIsNotNone(job.finished_at)

    def test_stop_queued_job_before_execution(self):
        started = threading.Event()
        release = threading.Event()

        def slow():
            started.set()

            if not release.wait(5):
                raise TimeoutError("Тест заблокирован")

            return "ok"

        with BoundedJobExecutor(1, 1) as executor:
            first = executor.submit(
                make_job(3),
                slow,
            )

            try:
                self.assertTrue(started.wait(5))

                queued = make_job(4)

                second = executor.submit_cooperative(
                    queued,
                    lambda token: 5,
                )

                self.assertTrue(
                    executor.request_stop(queued.job_id)
                )
            finally:
                release.set()

            self.assertEqual(
                first.result(timeout=5),
                "ok",
            )

            with self.assertRaises(AnalysisCancelled):
                second.result(timeout=5)

            self.assertEqual(
                queued.status,
                JobStatus.CANCELLED,
            )

    def test_unknown_and_noncooperative(self):
        started = threading.Event()
        release = threading.Event()

        def work():
            started.set()

            if not release.wait(5):
                raise TimeoutError("Тест заблокирован")

        with BoundedJobExecutor(1, 0) as executor:
            with self.assertRaises(KeyError):
                executor.request_stop("unknown")

            future = executor.submit(
                make_job(5),
                work,
            )

            try:
                self.assertTrue(started.wait(5))

                self.assertFalse(
                    executor.request_stop("job-5")
                )
            finally:
                release.set()

            future.result(timeout=5)

    def test_real_error_still_failed(self):
        job = make_job(6)

        def invalid(token):
            raise ValueError("Некорректный код")

        with BoundedJobExecutor(1, 0) as executor:
            future = executor.submit_cooperative(
                job,
                invalid,
            )

            with self.assertRaises(ValueError):
                future.result(timeout=5)

            self.assertEqual(
                job.status,
                JobStatus.FAILED,
            )


if __name__ == "__main__":
    unittest.main()
