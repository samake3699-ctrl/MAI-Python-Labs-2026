
"""Управление временем выполнения и остановкой операций."""

import threading
import tempfile
import unittest
from concurrent.futures import CancelledError
from pathlib import Path

from src.school.jobs import AnalysisJob, JobStatus
from src.school.persistent_pipeline import (
    PersistentAnalysisService,
)


def make_job(number):
    return AnalysisJob(
        job_id=f"cancel-job-{number}",
        submission_id=f"sub-{number}",
        submission_hash=f"hash-{number}",
        analyzer_id="demo",
        config_hash="config-v1",
    )


class TestPersistentCancellation(unittest.TestCase):

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "lab3.sqlite3"

    def test_queued_cancellation_saved_to_sqlite(self):
        started = threading.Event()
        release = threading.Event()

        def slow():
            started.set()
            if not release.wait(5):
                raise TimeoutError("Тест заблокирован")
            return {"done": True}

        with PersistentAnalysisService(
            self.path, 1, 1
        ) as service:
            first = service.submit(make_job(1), slow)

            try:
                self.assertTrue(started.wait(5))

                pending = make_job(2)
                second = service.submit(
                    pending,
                    lambda: {"unexpected": True},
                )

                self.assertTrue(
                    service.cancel(pending.job_id)
                )

                self.assertTrue(second.cancelled())

                with self.assertRaises(CancelledError):
                    second.result(timeout=5)

                self.assertEqual(
                    pending.status,
                    JobStatus.CANCELLED,
                )

                saved = service.jobs.get(pending.job_id)

                self.assertEqual(
                    saved.status,
                    JobStatus.CANCELLED,
                )

                self.assertIsNotNone(saved.finished_at)
                self.assertIsNone(
                    service.reports.get(pending.job_id)
                )

            finally:
                release.set()

            first.result(timeout=5)

        # Управление временем выполнения и остановкой операций.
        with PersistentAnalysisService(
            self.path
        ) as reopened:
            self.assertEqual(
                reopened.jobs.get(
                    "cancel-job-2"
                ).status,
                JobStatus.CANCELLED,
            )

    def test_running_job_cannot_be_cancelled(self):
        started = threading.Event()
        release = threading.Event()

        def slow():
            started.set()
            if not release.wait(5):
                raise TimeoutError("Тест заблокирован")
            return {"done": True}

        with PersistentAnalysisService(
            self.path, 1, 0
        ) as service:
            running = make_job(3)
            future = service.submit(running, slow)

            try:
                self.assertTrue(started.wait(5))

                self.assertFalse(
                    service.cancel(running.job_id)
                )

                self.assertEqual(
                    running.status,
                    JobStatus.RUNNING,
                )

            finally:
                release.set()

            self.assertEqual(
                future.result(timeout=5),
                {"done": True},
            )

            self.assertEqual(
                service.jobs.get(
                    running.job_id
                ).status,
                JobStatus.SUCCEEDED,
            )

    def test_unknown_job(self):
        with PersistentAnalysisService(
            self.path
        ) as service:
            with self.assertRaises(KeyError):
                service.cancel("not-found")

    def test_cannot_cancel_finished_job(self):
        with PersistentAnalysisService(
            self.path
        ) as service:
            job = make_job(4)

            service.submit(
                job,
                lambda: {"ok": True},
            ).result(timeout=5)

            self.assertFalse(service.cancel(job.job_id))

            self.assertEqual(
                service.jobs.get(job.job_id).status,
                JobStatus.SUCCEEDED,
            )

    def test_cancel_frees_queue_capacity(self):
        started = threading.Event()
        release = threading.Event()

        def slow():
            started.set()
            if not release.wait(5):
                raise TimeoutError("Тест заблокирован")
            return {"done": True}

        with PersistentAnalysisService(
            self.path, 1, 1
        ) as service:
            first = service.submit(make_job(5), slow)

            try:
                self.assertTrue(started.wait(5))

                service.submit(
                    make_job(6),
                    lambda: {"unused": True},
                )

                self.assertTrue(
                    service.cancel("cancel-job-6")
                )

                third = service.submit(
                    make_job(7),
                    lambda: {"ok": 7},
                )

            finally:
                release.set()

            first.result(timeout=5)

            self.assertEqual(
                third.result(timeout=5),
                {"ok": 7},
            )

            self.assertEqual(
                service.jobs.get(
                    "cancel-job-6"
                ).status,
                JobStatus.CANCELLED,
            )

            self.assertEqual(
                service.jobs.get(
                    "cancel-job-7"
                ).status,
                JobStatus.SUCCEEDED,
            )

    def test_analyzer_not_executed_when_cancelled(self):
        started = threading.Event()
        release = threading.Event()
        called = threading.Event()

        def slow():
            started.set()
            if not release.wait(5):
                raise TimeoutError("Тест заблокирован")
            return {"done": True}

        def forbidden():
            called.set()
            return {"should_not_run": True}

        with PersistentAnalysisService(
            self.path, 1, 1
        ) as service:
            first = service.submit(make_job(8), slow)

            try:
                self.assertTrue(started.wait(5))

                second = service.submit(
                    make_job(9),
                    forbidden,
                )

                self.assertTrue(
                    service.cancel("cancel-job-9")
                )

            finally:
                release.set()

            first.result(timeout=5)

            self.assertTrue(second.cancelled())
            self.assertFalse(called.is_set())


if __name__ == "__main__":
    unittest.main()
