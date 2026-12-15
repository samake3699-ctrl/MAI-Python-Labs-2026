
import unittest

from src.school.failures import (
    PermanentAnalysisError,
    TransientAnalysisError,
)
from src.school.retry_policy import RetryPolicy
from src.school.retry_runner import execute_with_retry


class TestRetryRunner(unittest.TestCase):

    def setUp(self):
        self.policy = RetryPolicy(
            max_attempts=3,
            base_delay=0.2,
            jitter_ratio=0.0,
        )
        self.delays = []

    def fake_sleep(self, seconds):
        self.delays.append(seconds)

    def test_success_first_attempt(self):
        attempts = []

        def operation():
            attempts.append(1)
            return "OK"

        result = execute_with_retry(
            operation,
            self.policy,
            sleep_fn=self.fake_sleep,
        )

        self.assertEqual(result, "OK")
        self.assertEqual(len(attempts), 1)
        self.assertEqual(self.delays, [])

    def test_transient_failure_then_success(self):
        attempts = []

        def operation():
            attempts.append(1)
            if len(attempts) < 3:
                raise TransientAnalysisError(
                    "Base occupee", "DB_BUSY"
                )
            return "SUCCESS"

        result = execute_with_retry(
            operation,
            self.policy,
            sleep_fn=self.fake_sleep,
        )

        self.assertEqual(result, "SUCCESS")
        self.assertEqual(len(attempts), 3)
        self.assertEqual(len(self.delays), 2)
        self.assertAlmostEqual(self.delays[0], 0.2)
        self.assertAlmostEqual(self.delays[1], 0.4)

    def test_permanent_error_stops(self):
        attempts = []

        def operation():
            attempts.append(1)
            raise PermanentAnalysisError(
                "Некорректный JSON", "INVALID_SCHEMA"
            )

        with self.assertRaises(PermanentAnalysisError):
            execute_with_retry(
                operation,
                self.policy,
                sleep_fn=self.fake_sleep,
            )

        self.assertEqual(len(attempts), 1)
        self.assertEqual(self.delays, [])

    def test_max_attempts_exhausted(self):
        attempts = []

        def operation():
            attempts.append(1)
            raise TransientAnalysisError(
                "Base occupee", "DB_BUSY"
            )

        with self.assertRaises(TransientAnalysisError):
            execute_with_retry(
                operation,
                self.policy,
                sleep_fn=self.fake_sleep,
            )

        self.assertEqual(len(attempts), 3)
        self.assertEqual(len(self.delays), 2)

    def test_unexpected_error_stops(self):
        attempts = []

        def operation():
            attempts.append(1)
            raise ValueError("Непредвиденная ошибка")

        with self.assertRaises(ValueError):
            execute_with_retry(
                operation,
                self.policy,
                sleep_fn=self.fake_sleep,
            )

        self.assertEqual(len(attempts), 1)
        self.assertEqual(self.delays, [])


if __name__ == "__main__":
    unittest.main()
