
import unittest

from src.school.failures import (
    PermanentAnalysisError,
    TransientAnalysisError,
)
from src.school.retry_policy import RetryPolicy


class TestRetryPolicy(unittest.TestCase):

    def setUp(self):
        self.policy = RetryPolicy(
            max_attempts=3,
            base_delay=0.2,
            max_delay=2.0,
            jitter_ratio=0.2,
        )

    def test_permanent_error(self):
        error = PermanentAnalysisError(
            "Некорректный JSON", "INVALID_SCHEMA"
        )
        self.assertFalse(self.policy.should_retry(error, 1))

    def test_transient_error(self):
        error = TransientAnalysisError(
            "SQLite occupee", "DB_BUSY"
        )
        self.assertTrue(self.policy.should_retry(error, 1))
        self.assertTrue(self.policy.should_retry(error, 2))

    def test_max_attempts(self):
        error = TransientAnalysisError(
            "SQLite occupee", "DB_BUSY"
        )
        self.assertFalse(self.policy.should_retry(error, 3))

    def test_backoff(self):
        self.assertAlmostEqual(
            self.policy.delay_seconds(1, 0.5), 0.2
        )
        self.assertAlmostEqual(
            self.policy.delay_seconds(2, 0.5), 0.4
        )

    def test_jitter(self):
        self.assertAlmostEqual(
            self.policy.delay_seconds(1, 0.0), 0.16
        )
        self.assertAlmostEqual(
            self.policy.delay_seconds(1, 1.0), 0.24
        )

    def test_invalid_configuration(self):
        with self.assertRaises(ValueError):
            RetryPolicy(max_attempts=0)

    def test_no_retry_after_last_attempt(self):
        with self.assertRaises(ValueError):
            self.policy.delay_seconds(3, 0.5)


if __name__ == "__main__":
    unittest.main()
