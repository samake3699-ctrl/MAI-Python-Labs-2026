"""Работа с постоянным хранилищем SQLite и согласованностью данных."""

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from src.school.diagnostics import safe_job_error
from src.school.failures import TransientAnalysisError
from src.school.jobs import AnalysisJob, JobStatus
from src.school.persistent_pipeline import PersistentAnalysisService
from src.school.retry_policy import RetryPolicy


class TestSafePersistentError(unittest.TestCase):
    def test_generic_exception_does_not_store_message(self):
        self.assertEqual(
            safe_job_error(ValueError('Bearer secret-123')),
            'ANALYSIS_INPUT_ERROR',
        )
        self.assertEqual(
            safe_job_error(RuntimeError('apikey=another-secret')),
            'ANALYSIS_FAILED',
        )

    def test_known_error_code_is_kept(self):
        error = TransientAnalysisError('private user content', 'DATABASE_UNAVAILABLE')
        self.assertEqual(safe_job_error(error), 'DATABASE_UNAVAILABLE')

    def test_unknown_error_code_is_redacted(self):
        error = TransientAnalysisError('private user content', 'SECRET_API_TOKEN_123')
        self.assertEqual(safe_job_error(error), 'REDACTED_ERROR_CODE')

    def test_database_never_records_sensitive_exception_message(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'redaction.sqlite3'
            secret = 'VERY_PRIVATE_TOKEN_123456'

            def fail():
                raise TransientAnalysisError(
                    'Bearer ' + secret,
                    'SECRET_API_TOKEN_123',
                )

            job = AnalysisJob(
                job_id='job-no-secret',
                submission_id='submission-synthetic',
                submission_hash='synthetic-hash',
                analyzer_id='demo',
                config_hash='demo-v1',
            )
            with PersistentAnalysisService(
                path,
                concurrency_limit=1,
                retry_policy=RetryPolicy(max_attempts=1),
            ) as service:
                future = service.submit(job, fail)
                with self.assertRaises(TransientAnalysisError):
                    future.result(timeout=10)
                saved = service.jobs.get(job.job_id)
                self.assertEqual(saved.status, JobStatus.FAILED)
                self.assertEqual(saved.error, 'REDACTED_ERROR_CODE')

            with closing(sqlite3.connect(path)) as connection:
                error_value = connection.execute(
                    'SELECT error FROM jobs WHERE job_id = ?',
                    (job.job_id,),
                ).fetchone()[0]
                attempt_codes = connection.execute(
                    'SELECT error_code FROM job_attempts WHERE job_id = ?',
                    (job.job_id,),
                ).fetchall()

            self.assertEqual(error_value, 'REDACTED_ERROR_CODE')
            self.assertEqual(attempt_codes, [('REDACTED_ERROR_CODE',)])
            self.assertNotIn(secret, error_value)
            self.assertNotIn(secret, repr(attempt_codes))


if __name__ == '__main__':
    unittest.main()
