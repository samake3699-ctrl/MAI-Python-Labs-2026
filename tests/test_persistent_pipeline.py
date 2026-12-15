
"""Работа с постоянным хранилищем SQLite и согласованностью данных."""

import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path

from src.school.executor import QueueFullError
from src.school.jobs import AnalysisJob, JobStatus
from src.school.persistent_pipeline import (
    PersistentAnalysisService,
)


def make_job(number: int) -> AnalysisJob:
    return AnalysisJob(
        job_id=f"job-{number}",
        submission_id=f"sub-{number}",
        submission_hash=f"hash-{number}",
        analyzer_id="demo",
        config_hash="config-v1",
    )


class TestPersistentPipeline(unittest.TestCase):

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "lab3.sqlite3"

    def test_success_saves_job_and_report(self):
        with PersistentAnalysisService(self.path) as service:
            job = make_job(1)
            future = service.submit(
                job,
                lambda: {"score": 0.8},
            )

            self.assertEqual(
                future.result(timeout=5),
                {"score": 0.8},
            )
            self.assertEqual(
                job.status,
                JobStatus.SUCCEEDED,
            )
            self.assertEqual(
                service.jobs.get("job-1").status,
                JobStatus.SUCCEEDED,
            )
            self.assertEqual(
                service.reports.get("job-1")["result"],
                {"score": 0.8},
            )

    def test_failure_is_saved_without_report(self):
        def fails():
            raise ValueError("Analyse impossible")

        with PersistentAnalysisService(self.path) as service:
            future = service.submit(make_job(2), fails)

            with self.assertRaisesRegex(
                ValueError, "Analyse impossible"
            ):
                future.result(timeout=5)

            saved = service.jobs.get("job-2")

            self.assertEqual(
                saved.status,
                JobStatus.FAILED,
            )
            self.assertEqual(
                saved.error,
                "ANALYSIS_INPUT_ERROR",
            )
            self.assertIsNone(
                service.reports.get("job-2")
            )

    def test_results_survive_reopening(self):
        with PersistentAnalysisService(self.path) as service:
            service.submit(
                make_job(3),
                lambda: {"ok": True},
            ).result(timeout=5)

        with PersistentAnalysisService(self.path) as reopened:
            self.assertEqual(
                reopened.jobs.get("job-3").status,
                JobStatus.SUCCEEDED,
            )
            self.assertEqual(
                reopened.reports.get("job-3")["result"],
                {"ok": True},
            )

    def test_non_serializable_result_is_failure(self):
        with PersistentAnalysisService(self.path) as service:
            future = service.submit(
                make_job(4),
                lambda: {"bad": object()},
            )

            with self.assertRaises(TypeError):
                future.result(timeout=5)

            self.assertEqual(
                service.jobs.get("job-4").status,
                JobStatus.FAILED,
            )
            self.assertIsNone(
                service.reports.get("job-4")
            )

    def test_full_queue_does_not_leave_ghost_job(self):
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
            try:
                first = service.submit(
                    make_job(5), slow
                )
                self.assertTrue(started.wait(5))

                second = service.submit(
                    make_job(6),
                    lambda: {"ok": True},
                )

                with self.assertRaises(QueueFullError):
                    service.submit(
                        make_job(7),
                        lambda: {"ok": True},
                    )

                self.assertIsNone(
                    service.jobs.get("job-7")
                )

            finally:
                release.set()

            first.result(timeout=5)
            second.result(timeout=5)

    def test_duplicate_id_preserves_original(self):
        with PersistentAnalysisService(self.path) as service:
            service.submit(
                make_job(8),
                lambda: {"score": 0.4},
            ).result(timeout=5)

            with self.assertRaises(sqlite3.IntegrityError):
                service.submit(
                    make_job(8),
                    lambda: {"score": 0.9},
                )

            self.assertEqual(
                service.reports.get(
                    "job-8"
                )["result"]["score"],
                0.4,
            )


if __name__ == "__main__":
    unittest.main()
