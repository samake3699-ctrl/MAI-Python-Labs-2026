
"""Работа с постоянным хранилищем SQLite и согласованностью данных."""

import sqlite3
import tempfile
import threading
import unittest

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from src.school.idempotency import (
    IdempotencyConflictError,
    SQLiteIdempotencyRegistry,
)

from src.school.jobs import AnalysisJob, JobStatus
from src.school.sqlite_jobs import SQLiteJobRepository


def make_job(
    number: int,
    submission_hash: str = "hash-v1",
) -> AnalysisJob:
    return AnalysisJob(
        job_id=f"job-{number}",
        submission_id="sub-001",
        submission_hash=submission_hash,
        analyzer_id="token-ast",
        config_hash="config-v1",
    )


class TestIdempotency(unittest.TestCase):

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)

        self.path = (
            Path(temporary.name) / "lab3.sqlite3"
        )

        self.registry = SQLiteIdempotencyRegistry(
            self.path
        )

        self.jobs = SQLiteJobRepository(
            self.path
        )

    def test_first_request_creates_job(self):
        result = self.registry.register(
            "request-1",
            make_job(1),
        )

        self.assertEqual(result.job_id, "job-1")
        self.assertTrue(result.created)

        self.assertEqual(
            self.jobs.get("job-1").status,
            JobStatus.QUEUED,
        )

        self.assertEqual(self.registry.count(), 1)

    def test_same_key_same_request_reuses_job_even_with_new_id(
        self,
    ):
        self.registry.register(
            "request-1",
            make_job(1),
        )

        result = self.registry.register(
            "request-1",
            make_job(99),
        )

        self.assertEqual(result.job_id, "job-1")
        self.assertFalse(result.created)

        self.assertIsNone(
            self.jobs.get("job-99")
        )

        self.assertEqual(self.registry.count(), 1)

    def test_changed_parameters_are_rejected(self):
        self.registry.register(
            "request-1",
            make_job(1),
        )

        with self.assertRaises(
            IdempotencyConflictError
        ):
            self.registry.register(
                "request-1",
                make_job(2, "hash-v2"),
            )

        self.assertIsNone(self.jobs.get("job-2"))

    def test_survives_reopening(self):
        self.registry.register(
            "request-1",
            make_job(1),
        )

        reopened = SQLiteIdempotencyRegistry(
            self.path
        )

        result = reopened.register(
            "request-1",
            make_job(2),
        )

        self.assertFalse(result.created)
        self.assertEqual(result.job_id, "job-1")

    def test_new_key_can_create_new_job(self):
        self.registry.register(
            "request-1",
            make_job(1),
        )

        result = self.registry.register(
            "request-2",
            make_job(2),
        )

        self.assertTrue(result.created)
        self.assertEqual(self.registry.count(), 2)

    def test_invalid_keys_rejected(self):
        for key in (
            "",
            "  ",
            " key ",
            "a" * 129,
            None,
        ):
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    self.registry.register(
                        key,
                        make_job(1),
                    )

        self.assertEqual(self.registry.count(), 0)

    def test_failed_second_insert_rolls_back_job(self):
        with closing(
            sqlite3.connect(self.path)
        ) as connection:
            with connection:
                connection.execute("""
                    CREATE TRIGGER block_idempotency
                    BEFORE INSERT ON idempotency_requests
                    BEGIN
                        SELECT RAISE(
                            ABORT,
                            'simulated failure'
                        );
                    END
                """)

        with self.assertRaises(
            sqlite3.IntegrityError
        ):
            self.registry.register(
                "request-1",
                make_job(1),
            )

        self.assertIsNone(self.jobs.get("job-1"))
        self.assertEqual(self.registry.count(), 0)

    def test_concurrent_requests_create_exactly_one_job(
        self,
    ):
        barrier = threading.Barrier(2)

        def register(number: int):
            barrier.wait(timeout=5)

            registry = SQLiteIdempotencyRegistry(
                self.path
            )

            return registry.register(
                "same-key",
                make_job(number),
            )

        with ThreadPoolExecutor(
            max_workers=2
        ) as pool:
            first = pool.submit(register, 1)
            second = pool.submit(register, 2)

            results = [
                first.result(timeout=10),
                second.result(timeout=10),
            ]

        self.assertEqual(
            sum(result.created for result in results),
            1,
        )

        self.assertEqual(
            results[0].job_id,
            results[1].job_id,
        )

        self.assertEqual(self.registry.count(), 1)

    def test_duplicate_job_id_with_new_key_is_not_inserted(
        self,
    ):
        self.registry.register(
            "request-1",
            make_job(1),
        )

        with self.assertRaises(
            sqlite3.IntegrityError
        ):
            self.registry.register(
                "request-2",
                make_job(1),
            )

        self.assertEqual(self.registry.count(), 1)


if __name__ == "__main__":
    unittest.main()
