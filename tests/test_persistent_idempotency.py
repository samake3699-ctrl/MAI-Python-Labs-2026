
"""Работа с постоянным хранилищем SQLite и согласованностью данных."""

import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from src.school.executor import QueueFullError
from src.school.idempotency import IdempotencyConflictError
from src.school.jobs import AnalysisJob, JobStatus
from src.school.persistent_pipeline import (
    PersistentAnalysisService,
)


def make_job(number, submission_hash="hash-1"):
    return AnalysisJob(
        job_id=f"job-{number}",
        submission_id="sub-1",
        submission_hash=submission_hash,
        analyzer_id="token-ast",
        config_hash="config-1",
    )


class TestPersistentIdempotency(unittest.TestCase):

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "lab3.sqlite3"

    def test_repeat_runs_only_once(self):
        calls = []

        def analyzer():
            calls.append("run")
            return {"score": 0.8}

        with PersistentAnalysisService(self.path) as service:
            first, future1 = service.submit_idempotent(
                "request-a", make_job(1), analyzer
            )

            second, future2 = service.submit_idempotent(
                "request-a", make_job(99), analyzer
            )

            self.assertTrue(first.created)
            self.assertFalse(second.created)

            self.assertEqual(first.job_id, second.job_id)
            self.assertIs(future1, future2)

            self.assertEqual(
                future1.result(timeout=5),
                {"score": 0.8},
            )

            self.assertEqual(len(calls), 1)
            self.assertEqual(service.idempotency.count(), 1)
            self.assertIsNone(service.jobs.get("job-99"))

    def test_reuse_after_restart(self):
        with PersistentAnalysisService(self.path) as service:
            service.submit_idempotent(
                "request-b",
                make_job(2),
                lambda: {"ok": True},
            )[1].result(timeout=5)

        with PersistentAnalysisService(self.path) as service:
            registration, future = service.submit_idempotent(
                "request-b",
                make_job(20),
                lambda: {"not_run": True},
            )

            self.assertFalse(registration.created)
            self.assertEqual(registration.job_id, "job-2")
            self.assertIsNone(future)

            self.assertEqual(
                service.reports.get("job-2")["result"],
                {"ok": True},
            )

    def test_changed_request_is_conflict(self):
        with PersistentAnalysisService(self.path) as service:
            service.submit_idempotent(
                "request-c",
                make_job(3),
                lambda: {"ok": True},
            )[1].result(timeout=5)

            with self.assertRaises(IdempotencyConflictError):
                service.submit_idempotent(
                    "request-c",
                    make_job(33, "different-hash"),
                    lambda: {"ok": False},
                )

            self.assertEqual(service.idempotency.count(), 1)

    def test_full_queue_cleans_reservation(self):
        started = threading.Event()
        release = threading.Event()

        def slow():
            started.set()
            if not release.wait(5):
                raise TimeoutError("Тест заблокирован")
            return {"ok": True}

        with PersistentAnalysisService(
            self.path, 1, 1
        ) as service:
            first = service.submit(make_job(4), slow)

            try:
                self.assertTrue(started.wait(5))

                second = service.submit(
                    make_job(5),
                    lambda: {"ok": True},
                )

                with self.assertRaises(QueueFullError):
                    service.submit_idempotent(
                        "request-full",
                        make_job(6),
                        lambda: {"ok": True},
                    )

                self.assertIsNone(service.jobs.get("job-6"))
                self.assertEqual(
                    service.idempotency.count(),
                    0,
                )

            finally:
                release.set()

            first.result(timeout=5)
            second.result(timeout=5)

            registration, future = service.submit_idempotent(
                "request-full",
                make_job(6),
                lambda: {"ok": True},
            )

            self.assertTrue(registration.created)
            self.assertEqual(
                future.result(timeout=5),
                {"ok": True},
            )

    def test_two_simultaneous_identical_requests(self):
        barrier = threading.Barrier(2)
        calls = []
        lock = threading.Lock()

        def analyzer():
            with lock:
                calls.append(1)
            return {"ok": True}

        with PersistentAnalysisService(
            self.path, 1, 1
        ) as service:

            def request(number):
                barrier.wait(timeout=5)

                return service.submit_idempotent(
                    "same-key",
                    make_job(number),
                    analyzer,
                )

            with ThreadPoolExecutor(max_workers=2) as pool:
                left = pool.submit(request, 11)
                right = pool.submit(request, 12)

                results = [
                    left.result(timeout=10),
                    right.result(timeout=10),
                ]

            self.assertEqual(
                sum(
                    registration.created
                    for registration, _ in results
                ),
                1,
            )

            self.assertEqual(
                results[0][0].job_id,
                results[1][0].job_id,
            )

            self.assertIs(
                results[0][1],
                results[1][1],
            )

            results[0][1].result(timeout=5)
            self.assertEqual(len(calls), 1)

    def test_closed_executor_rolls_back_registration(self):
        service = PersistentAnalysisService(self.path)
        service.shutdown()

        with self.assertRaises(RuntimeError):
            service.submit_idempotent(
                "closed-key",
                make_job(30),
                lambda: {"ok": True},
            )

        self.assertEqual(
            service.idempotency.count(),
            0,
        )
        self.assertIsNone(service.jobs.get("job-30"))

    def test_original_submit_still_works(self):
        with PersistentAnalysisService(self.path) as service:
            result = service.submit(
                make_job(40),
                lambda: {"score": 0.4},
            ).result(timeout=5)

            self.assertEqual(result, {"score": 0.4})

            self.assertEqual(
                service.jobs.get("job-40").status,
                JobStatus.SUCCEEDED,
            )


if __name__ == "__main__":
    unittest.main()
