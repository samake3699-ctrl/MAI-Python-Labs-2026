
"""Tests du benchmark concurrent et de la persistance."""

import tempfile
import unittest
from pathlib import Path

from src.school.load_benchmark import (
    benchmark_delayed,
    render_markdown,
    run_batch,
)


class TestLoadBenchmark(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def test_sequential_mode(self):
        result = run_batch(
            self.folder / "sequential.sqlite3",
            jobs_count=8,
            workers=1,
            queue_limit=0,
            delay_seconds=0.001,
            fail_every=0,
        )

        self.assertEqual(result["succeeded"], 8)
        self.assertEqual(result["failed"], 0)
        self.assertEqual(result["reports_saved"], 8)
        self.assertEqual(
            result["max_active_analyzers"], 1
        )
        self.assertTrue(result["sqlite_consistent"])

    def test_concurrent_mode_stays_bounded(self):
        result = run_batch(
            self.folder / "threads.sqlite3",
            jobs_count=20,
            workers=3,
            queue_limit=2,
            delay_seconds=0.01,
            fail_every=0,
        )

        self.assertEqual(result["jobs"], 20)
        self.assertEqual(result["succeeded"], 20)
        self.assertLessEqual(
            result["max_active_analyzers"], 3
        )
        self.assertGreaterEqual(
            result["max_active_analyzers"], 1
        )

    def test_simulated_failures_are_persisted(self):
        result = run_batch(
            self.folder / "errors.sqlite3",
            jobs_count=12,
            workers=2,
            queue_limit=3,
            delay_seconds=0.001,
            fail_every=4,
        )

        self.assertEqual(result["succeeded"], 9)
        self.assertEqual(result["failed"], 3)
        self.assertEqual(result["reports_saved"], 9)

    def test_modes_use_identical_workload(self):
        report = benchmark_delayed(
            jobs_count=12,
            delay_seconds=0.001,
            concurrent_workers=3,
            queue_limit=2,
            repeats=1,
            fail_every=4,
        )

        self.assertEqual(
            [item["mode"] for item in report["results"]],
            ["sequential", "threads"],
        )

        for row in report["results"]:
            self.assertEqual(
                row["runs"][0]["failed"], 3
            )
            self.assertEqual(
                row["runs"][0]["succeeded"], 9
            )

    def test_markdown_summary(self):
        report = benchmark_delayed(
            jobs_count=4,
            delay_seconds=0.001,
            concurrent_workers=2,
            repeats=1,
            fail_every=0,
        )

        markdown = render_markdown(report)

        self.assertIn("sequential", markdown)
        self.assertIn("threads", markdown)
        self.assertIn("SQLite", markdown)

    def test_invalid_parameters(self):
        with self.assertRaises(ValueError):
            benchmark_delayed(jobs_count=0)

        with self.assertRaises(ValueError):
            benchmark_delayed(repeats=0)

        with self.assertRaises(ValueError):
            run_batch(
                self.folder / "bad.sqlite3",
                jobs_count=3,
                workers=0,
                queue_limit=0,
                delay_seconds=0.01,
                fail_every=0,
            )


if __name__ == "__main__":
    unittest.main()
