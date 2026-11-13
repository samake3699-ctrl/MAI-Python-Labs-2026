
"""Tests du plugin défaillant et des diagnostics Lab 4."""

import json
import tempfile
import unittest
from pathlib import Path

from src.school.jobs import JobStatus
from src.school.lab4_plugin_demo import run_plugin_demo
from src.school.sqlite_attempts import SQLiteAttemptRepository
from src.school.sqlite_jobs import SQLiteJobRepository
from src.school.sqlite_reports import SQLiteReportRepository


class TestLab4PluginDemo(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        root = Path(self.temp_dir.name)

        self.database = root / "plugin_test.sqlite3"
        self.output = root / "diagnostics"

    def test_failed_plugin_does_not_block_other_job(self):
        result = run_plugin_demo(
            self.database,
            self.output,
        )

        jobs = SQLiteJobRepository(self.database)
        reports = SQLiteReportRepository(self.database)
        attempts = SQLiteAttemptRepository(self.database)

        failed_id = result["failed_job_id"]
        success_id = result["successful_job_id"]

        self.assertEqual(
            jobs.get(failed_id).status,
            JobStatus.FAILED,
        )

        self.assertEqual(
            jobs.get(success_id).status,
            JobStatus.SUCCEEDED,
        )

        self.assertIsNone(reports.get(failed_id))
        self.assertIsNotNone(reports.get(success_id))

        self.assertEqual(reports.count(), 1)

        # Une erreur permanente ne doit pas
        # provoquer plusieurs tentatives.
        self.assertEqual(
            result["failed_plugin_calls"], 1
        )

        failed_history = attempts.list_for_job(
            failed_id
        )

        healthy_history = attempts.list_for_job(
            success_id
        )

        self.assertEqual(len(failed_history), 1)
        self.assertEqual(len(healthy_history), 1)

        self.assertEqual(
            failed_history[0]["error_code"],
            "PLUGIN_INVALID_DATA",
        )

        self.assertEqual(
            healthy_history[0]["status"],
            "succeeded",
        )

    def test_diagnostics_export(self):
        run_plugin_demo(
            self.database,
            self.output,
        )

        summary_file = (
            self.output / "diagnostic_summary.json"
        )

        logs_file = (
            self.output / "diagnostic_logs.jsonl"
        )

        self.assertTrue(summary_file.exists())
        self.assertTrue(logs_file.exists())

        summary = json.loads(
            summary_file.read_text(encoding="utf-8")
        )

        self.assertEqual(summary["total_jobs"], 2)
        self.assertEqual(
            summary["jobs_by_status"]["failed"], 1
        )
        self.assertEqual(
            summary["jobs_by_status"]["succeeded"], 1
        )
        self.assertEqual(summary["retry_count"], 0)

        events = [
            json.loads(line)
            for line in logs_file.read_text(
                encoding="utf-8"
            ).splitlines()
        ]

        self.assertEqual(len(events), 2)

        self.assertEqual(
            {event["status"] for event in events},
            {"failed", "succeeded"},
        )


if __name__ == "__main__":
    unittest.main()
