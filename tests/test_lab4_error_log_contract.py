"""Lab 4: dependency retry, log redaction and analyzer version."""

import tempfile
import unittest
from pathlib import Path

from src.school.diagnostics import collect_diagnostics, safe_error_code
from src.school.failures import TransientAnalysisError
from src.school.jobs import AnalysisJob, JobStatus
from src.school.persistent_pipeline import PersistentAnalysisService
from src.school.retry_policy import RetryPolicy
from src.school.sqlite_attempts import SQLiteAttemptRepository


class TestLab4ErrorLogContract(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.db = Path(self.folder.name) / "test.sqlite3"
        self.policy = RetryPolicy(
            max_attempts=2, base_delay=0.001,
            max_delay=0.01, jitter_ratio=0.0,
        )

    def new_job(self, job_id):
        return AnalysisJob(
            job_id=job_id,
            submission_id="sub-" + job_id,
            submission_hash="hash-" + job_id,
            analyzer_id="demo",
            config_hash="config-v1",
        )

    def test_allowed_and_sensitive_error_codes(self):
        self.assertEqual(safe_error_code("DB_BUSY"), "DB_BUSY")
        self.assertEqual(safe_error_code("PLUGIN_INVALID_DATA"), "PLUGIN_INVALID_DATA")
        self.assertEqual(safe_error_code("DATABASE_UNAVAILABLE"), "DATABASE_UNAVAILABLE")
        self.assertEqual(safe_error_code("SECRET_API_TOKEN_ABC123"), "REDACTED_ERROR_CODE")
        self.assertEqual(safe_error_code("Bearer example-secret"), "REDACTED_ERROR_CODE")

    def test_transient_dependency_is_retried_with_limit(self):
        calls = []

        class UnavailableDependency:
            analyzer_version = "2.5"

            def __call__(self):
                calls.append(1)
                raise TransientAnalysisError(
                    "dependency temporarily unavailable", "DATABASE_UNAVAILABLE"
                )

        with PersistentAnalysisService(
            self.db, concurrency_limit=1, retry_policy=self.policy
        ) as service:
            future = service.submit(self.new_job("job-dependency"), UnavailableDependency())
            with self.assertRaises(TransientAnalysisError):
                future.result(timeout=10)
            self.assertEqual(service.jobs.get("job-dependency").status, JobStatus.FAILED)

        self.assertEqual(len(calls), 2)
        history = SQLiteAttemptRepository(self.db).list_for_job("job-dependency")
        self.assertEqual(len(history), 2)
        self.assertEqual([x["error_code"] for x in history],
                         ["DATABASE_UNAVAILABLE", "DATABASE_UNAVAILABLE"])
        self.assertEqual([x["analyzer_version"] for x in history], ["2.5", "2.5"])

    def test_sensitive_code_is_not_persisted_in_attempts_or_export(self):
        def failing_operation():
            raise TransientAnalysisError("temporary error", "SECRET_API_TOKEN_ABC123")

        with PersistentAnalysisService(
            self.db, concurrency_limit=1,
            retry_policy=RetryPolicy(max_attempts=1)
        ) as service:
            future = service.submit(self.new_job("job-secret"), failing_operation)
            with self.assertRaises(TransientAnalysisError):
                future.result(timeout=10)

        history = SQLiteAttemptRepository(self.db).list_for_job("job-secret")
        self.assertEqual(history[0]["error_code"], "REDACTED_ERROR_CODE")
        report = collect_diagnostics(self.db)
        self.assertEqual(report["events"][0]["error_code"], "REDACTED_ERROR_CODE")
        self.assertNotIn("SECRET_API_TOKEN_ABC123", repr(report))

    def test_analyzer_version_is_persisted(self):
        class VersionedSuccess:
            analyzer_version = "5.4"

            def __call__(self):
                return {"review_required": False}

        with PersistentAnalysisService(self.db, retry_policy=self.policy) as service:
            future = service.submit(self.new_job("job-version"), VersionedSuccess())
            self.assertEqual(future.result(timeout=10)["review_required"], False)

        attempts = SQLiteAttemptRepository(self.db).list_for_job("job-version")
        self.assertEqual(attempts[0]["analyzer_version"], "5.4")


if __name__ == "__main__":
    unittest.main()
