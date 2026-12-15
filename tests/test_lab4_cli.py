
"""Проверка корректности и ожидаемого поведения."""

import io
import json
import tempfile
import unittest

from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

from src.school.jobs import AnalysisJob, JobStatus
from src.school.lab4_cli import main
from src.school.sqlite_jobs import SQLiteJobRepository
from src.school.sqlite_attempts import SQLiteAttemptRepository


class TestLab4CLI(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        root = Path(self.temp_dir.name)
        self.database = root / "lab4.sqlite3"
        self.output = root / "diagnostics"

        self.jobs = SQLiteJobRepository(self.database)
        self.attempts = SQLiteAttemptRepository(
            self.database
        )

        job = AnalysisJob(
            job_id="cli-job-001",
            submission_id="cli-sub-001",
            submission_hash="hash-001",
            analyzer_id="demo",
            config_hash="config-v1",
        )

        self.jobs.add(job)
        job.transition(JobStatus.RUNNING)
        self.jobs.update_status(job)

        self.attempts.start(
            "cli-job-001", 1, "corr-001", "1.0"
        )

    def run_cli(self, *arguments):
        output = io.StringIO()

        with redirect_stdout(output):
            code = main([
                "--db",
                str(self.database),
                *arguments,
            ])

        return code, json.loads(output.getvalue())

    def test_status(self):
        code, result = self.run_cli(
            "status", "cli-job-001"
        )

        self.assertEqual(code, 0)
        self.assertEqual(result["status"], "running")
        self.assertEqual(result["attempts"], 1)
        self.assertFalse(result["has_report"])

    def test_attempt_history(self):
        code, history = self.run_cli(
            "attempts", "cli-job-001"
        )

        self.assertEqual(code, 0)
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["attempt_no"], 1)
        self.assertEqual(history[0]["status"], "running")

    def test_diagnostics(self):
        code, summary = self.run_cli(
            "diagnostics",
            "--out",
            str(self.output),
        )

        self.assertEqual(code, 0)
        self.assertEqual(summary["total_jobs"], 1)

        self.assertTrue(
            (self.output / "diagnostic_summary.json").exists()
        )
        self.assertTrue(
            (self.output / "diagnostic_logs.jsonl").exists()
        )

    def test_recovery_requires_confirmation(self):
        stderr = io.StringIO()

        with redirect_stderr(stderr):
            code = main([
                "--db",
                str(self.database),
                "recover",
            ])

        self.assertEqual(code, 2)
        self.assertEqual(
            self.jobs.get("cli-job-001").status,
            JobStatus.RUNNING,
        )

    def test_recovery(self):
        code, result = self.run_cli(
            "recover",
            "--confirm-no-workers",
        )

        self.assertEqual(code, 0)
        self.assertEqual(
            result["attempts_interrupted"], 1
        )
        self.assertEqual(
            result["running_recovered"], 1
        )

        saved = self.jobs.get("cli-job-001")
        self.assertEqual(saved.status, JobStatus.FAILED)

        history = self.attempts.list_for_job(
            "cli-job-001"
        )

        self.assertEqual(
            history[0]["status"],
            "interrupted",
        )


if __name__ == "__main__":
    unittest.main()
