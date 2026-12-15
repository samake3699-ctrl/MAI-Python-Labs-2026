
"""Проверка корректности и ожидаемого поведения."""

import threading
import unittest

from src.school.executor import (
    BoundedJobExecutor,
    QueueFullError,
)
from src.school.jobs import AnalysisJob, JobStatus


def make_job(number: int) -> AnalysisJob:
    return AnalysisJob(
        job_id=f"job-{number}",
        submission_id=f"sub-{number}",
        submission_hash=f"hash-{number}",
        analyzer_id="stub",
        config_hash="config-1",
    )


class TestBoundedJobExecutor(unittest.TestCase):

    def test_success_and_value(self):
        job = make_job(1)

        with BoundedJobExecutor(2, 1) as executor:
            future = executor.submit(job, lambda: 42)
            self.assertEqual(
                future.result(timeout=5), 42
            )

        self.assertEqual(
            job.status, JobStatus.SUCCEEDED
        )
        self.assertIsNotNone(job.started_at)
        self.assertIsNotNone(job.finished_at)

    def test_analyzer_failure_does_not_stop_other_jobs(self):
        bad_job = make_job(1)
        good_job = make_job(2)

        def fails():
            raise ValueError("Analyse impossible")

        with BoundedJobExecutor(1, 2) as executor:
            bad = executor.submit(bad_job, fails)
            good = executor.submit(
                good_job, lambda: "OK"
            )

            with self.assertRaisesRegex(
                ValueError, "Analyse impossible"
            ):
                bad.result(timeout=5)

            self.assertEqual(
                good.result(timeout=5), "OK"
            )

        self.assertEqual(
            bad_job.status, JobStatus.FAILED
        )
        self.assertEqual(
            bad_job.error, "Analyse impossible"
        )
        self.assertEqual(
            good_job.status, JobStatus.SUCCEEDED
        )

    def test_queue_limit_rejects_overflow(self):
        started = threading.Event()
        release = threading.Event()

        def slow():
            started.set()

            if not release.wait(timeout=5):
                raise TimeoutError("Тест заблокирован")

            return "done"

        with BoundedJobExecutor(1, 1) as executor:
            try:
                first = executor.submit(
                    make_job(1), slow
                )

                self.assertTrue(
                    started.wait(timeout=5)
                )

                second = executor.submit(
                    make_job(2), lambda: 2
                )

                overflow = make_job(3)

                with self.assertRaises(QueueFullError):
                    executor.submit(
                        overflow, lambda: 3
                    )

                self.assertEqual(
                    overflow.status, JobStatus.QUEUED
                )

            finally:
                release.set()

            self.assertEqual(
                first.result(timeout=5), "done"
            )
            self.assertEqual(
                second.result(timeout=5), 2
            )

    def test_twenty_jobs_never_exceed_three_active(self):
        gate = threading.Event()
        ready = threading.Event()
        lock = threading.Lock()

        active = 0
        maximum = 0
        started_count = 0

        def work():
            nonlocal active, maximum, started_count

            with lock:
                active += 1
                started_count += 1
                maximum = max(maximum, active)

                if started_count >= 3:
                    ready.set()

            try:
                if not gate.wait(timeout=5):
                    raise TimeoutError("Тест заблокирован")

                return 1

            finally:
                with lock:
                    active -= 1

        with BoundedJobExecutor(3, 17) as executor:
            jobs = [
                make_job(i) for i in range(20)
            ]

            try:
                futures = [
                    executor.submit(job, work)
                    for job in jobs
                ]

                self.assertTrue(
                    ready.wait(timeout=5)
                )

                with lock:
                    self.assertEqual(active, 3)

            finally:
                gate.set()

            self.assertEqual(
                sum(
                    future.result(timeout=10)
                    for future in futures
                ),
                20,
            )

        self.assertLessEqual(maximum, 3)
        self.assertEqual(active, 0)
        self.assertTrue(
            all(
                job.status is JobStatus.SUCCEEDED
                for job in jobs
            )
        )

    def test_duplicate_id_rejected(self):
        gate = threading.Event()
        started = threading.Event()

        def slow():
            started.set()
            gate.wait(timeout=5)

        with BoundedJobExecutor(1, 1) as executor:
            try:
                future = executor.submit(
                    make_job(1), slow
                )

                self.assertTrue(
                    started.wait(timeout=5)
                )

                with self.assertRaisesRegex(
                    ValueError, "уже использован"
                ):
                    executor.submit(
                        make_job(1), lambda: 1
                    )

            finally:
                gate.set()

            future.result(timeout=5)

    def test_invalid_limits_and_closed_executor(self):
        with self.assertRaises(ValueError):
            BoundedJobExecutor(concurrency_limit=0)

        with self.assertRaises(ValueError):
            BoundedJobExecutor(queue_limit=-1)

        executor = BoundedJobExecutor(1, 0)
        executor.shutdown()

        with self.assertRaises(RuntimeError):
            executor.submit(
                make_job(1), lambda: None
            )


if __name__ == "__main__":
    unittest.main()
