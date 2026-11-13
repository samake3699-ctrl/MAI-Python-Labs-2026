
import tempfile
import unittest
from pathlib import Path

from src.school.failures import TransientAnalysisError
from src.school.jobs import AnalysisJob, JobStatus
from src.school.persistent_pipeline import PersistentAnalysisService
from src.school.retry_policy import RetryPolicy


class TestPersistentRetry(unittest.TestCase):

    def test_retry_then_success_in_sqlite(self):
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "retry_test.sqlite3"

            attempts = 0

            def analyzer():
                nonlocal attempts
                attempts += 1

                if attempts < 3:
                    raise TransientAnalysisError(
                        "SQLite temporairement occupee",
                        "DB_BUSY",
                    )

                return {
                    "score": 0.75,
                    "review_required": False,
                }

            policy = RetryPolicy(
                max_attempts=3,
                base_delay=0.001,
                max_delay=0.01,
                jitter_ratio=0.0,
            )

            with PersistentAnalysisService(
                database,
                concurrency_limit=1,
                retry_policy=policy,
            ) as service:

                job = AnalysisJob(
                    job_id="retry-job-001",
                    submission_id="retry-submission-001",
                    submission_hash="retry-hash-001",
                    analyzer_id="retry-demo",
                    config_hash="config-v1",
                )

                future = service.submit(job, analyzer)

                result = future.result(timeout=10)

                saved_job = service.jobs.get(job.job_id)
                saved_report = service.reports.get(job.job_id)

                self.assertEqual(attempts, 3)
                self.assertEqual(result["score"], 0.75)

                self.assertEqual(
                    saved_job.status,
                    JobStatus.SUCCEEDED,
                )

                self.assertIsNotNone(saved_report)
                self.assertEqual(
                    saved_report["result"]["score"],
                    0.75,
                )


if __name__ == "__main__":
    unittest.main()
