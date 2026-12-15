
"""Работа с постоянным хранилищем SQLite и согласованностью данных."""

import tempfile
import unittest
from pathlib import Path

from src.school.failures import TransientAnalysisError
from src.school.jobs import AnalysisJob, JobStatus
from src.school.persistent_pipeline import PersistentAnalysisService
from src.school.retry_policy import RetryPolicy
from src.school.sqlite_attempts import SQLiteAttemptRepository
from src.school.sqlite_reports import SQLiteReportRepository


class TestRetryAttemptHistory(unittest.TestCase):

    def test_three_attempts_and_final_report(self):

        with tempfile.TemporaryDirectory() as folder:
            db_path = Path(folder) / "lab4_test.sqlite3"

            attempt_count = 0

            def analyzer():
                nonlocal attempt_count
                attempt_count += 1

                if attempt_count < 3:
                    raise TransientAnalysisError(
                        "Database temporarily busy",
                        "DB_BUSY",
                    )

                return {
                    "score": 0.85,
                    "review_required": False,
                }

            policy = RetryPolicy(
                max_attempts=3,
                base_delay=0.001,
                max_delay=0.01,
                jitter_ratio=0.0,
            )

            with PersistentAnalysisService(
                db_path,
                concurrency_limit=1,
                retry_policy=policy,
            ) as service:

                job = AnalysisJob(
                    job_id="lab4-history-001",
                    submission_id="lab4-sub-001",
                    submission_hash="hash-lab4-001",
                    analyzer_id="demo-analyzer",
                    config_hash="config-v1",
                )

                future = service.submit(job, analyzer)
                result = future.result(timeout=10)

                saved_job = service.jobs.get(job.job_id)

                self.assertEqual(attempt_count, 3)
                self.assertEqual(result["score"], 0.85)
                self.assertEqual(
                    saved_job.status,
                    JobStatus.SUCCEEDED,
                )

            # Работа с постоянным хранилищем SQLite и согласованностью данных.
            attempts_repo = SQLiteAttemptRepository(db_path)
            reports_repo = SQLiteReportRepository(db_path)

            history = attempts_repo.list_for_job(
                "lab4-history-001"
            )

            self.assertEqual(len(history), 3)

            self.assertEqual(
                [row["attempt_no"] for row in history],
                [1, 2, 3],
            )

            self.assertEqual(
                [row["status"] for row in history],
                ["failed", "failed", "succeeded"],
            )

            self.assertEqual(
                history[0]["error_code"],
                "DB_BUSY",
            )

            self.assertEqual(
                history[1]["error_code"],
                "DB_BUSY",
            )

            report = reports_repo.get("lab4-history-001")

            self.assertIsNotNone(report)
            self.assertEqual(
                report["result"]["score"],
                0.85,
            )


if __name__ == "__main__":
    unittest.main()
