"""Lab 3: lot de vingt jobs avec limitation 3/5 et echec non bloquant."""

import unittest

from src.school.lab3_batch_cli import run_batch


class TestLab3BatchCLI(unittest.TestCase):
    def test_20_jobs_limit_three_with_failures(self):
        result = run_batch(jobs_count=20, workers=3, queue=5, fail_every=7)
        self.assertEqual(result["requested"], 20)
        self.assertEqual(len(result["jobs"]), 20)
        states = [item["status"] for item in result["jobs"]]
        self.assertEqual(states.count("failed"), 2)
        self.assertEqual(states.count("succeeded"), 18)

    def test_invalid_configuration_rejected(self):
        with self.assertRaises(ValueError):
            run_batch(workers=0)


if __name__ == "__main__":
    unittest.main()
