"""Lab 1: approfondissement Python Core du decorateur type."""

import inspect
import unittest

from src.school.timing import measure_time


class TestTimingDecorator(unittest.TestCase):
    def test_return_value_and_metric(self):
        observations = []

        @measure_time(lambda name, ms: observations.append((name, ms)))
        def add(a: int, b: int) -> int:
            """Addition simple."""
            return a + b

        self.assertEqual(add(2, 3), 5)
        self.assertEqual(observations[0][0], "add")
        self.assertGreaterEqual(observations[0][1], 0)

    def test_function_metadata_preserved(self):
        @measure_time(lambda name, ms: None)
        def greeting(name: str) -> str:
            """Say hello."""
            return f"Hi {name}"

        self.assertEqual(greeting.__name__, "greeting")
        self.assertEqual(greeting.__doc__, "Say hello.")
        self.assertIn("name", inspect.signature(greeting).parameters)
        self.assertIsNotNone(greeting.__wrapped__)

    def test_errors_propagate_and_time_is_recorded(self):
        observations = []

        @measure_time(lambda name, ms: observations.append(name))
        def fail() -> None:
            raise ValueError("planned test error")

        with self.assertRaises(ValueError):
            fail()
        self.assertEqual(observations, ["fail"])


if __name__ == "__main__":
    unittest.main()
