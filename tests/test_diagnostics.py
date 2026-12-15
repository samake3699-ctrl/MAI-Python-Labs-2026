
"""Проверка корректности и ожидаемого поведения."""

import json
import tempfile
import unittest

from pathlib import Path

from src.school.diagnostics import (
    collect_diagnostics,
    export_diagnostics,
    safe_error_code,
)
from src.school.jobs import AnalysisJob, JobStatus
from src.school.sqlite_jobs import SQLiteJobRepository
from src.school.sqlite_attempts import SQLiteAttemptRepository


class TestDiagnostics(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        self.database = (
            Path(self.temp_dir.name) / "diagnostics.sqlite3"
        )

        self.jobs = SQLiteJobRepository(self.database)
        self.attempts = SQLiteAttemptRepository(self.database)

    def create_job(self, job_id):
        job = AnalysisJob(
            job_id=job_id,
            submission_id=f"sub-{job_id}",
            submission_hash=f"hash-{job_id}",
            analyzer_id="demo",
            config_hash="config-v1",
        )

        self.jobs.add(job)
        return job

    def test_empty_database(self):
        """Работа с постоянным хранилищем SQLite и согласованностью данных."""

        report = collect_diagnostics(self.database)
        summary = report["summary"]

        self.assertEqual(summary["total_jobs"], 0)
        self.assertEqual(summary["total_attempts"], 0)
        self.assertEqual(summary["retry_count"], 0)
        self.assertEqual(report["events"], [])

    def test_statuses_and_retry_count(self):
        """Управление заданиями и ограничением конкурентного выполнения."""

        job = self.create_job("job-001")
        self.create_job("job-002")

        job.transition(JobStatus.RUNNING)
        self.jobs.update_status(job)

        self.attempts.start(
            "job-001", 1, "corr-001", "1.0"
        )

        self.attempts.finish(
            "job-001", 1, "failed", 50.0, "DB_BUSY"
        )

        self.attempts.start(
            "job-001", 2, "corr-001", "1.0"
        )

        self.attempts.finish(
            "job-001", 2, "succeeded", 150.0
        )

        report = collect_diagnostics(self.database)
        summary = report["summary"]

        self.assertEqual(summary["total_jobs"], 2)
        self.assertEqual(
            summary["jobs_by_status"]["running"], 1
        )
        self.assertEqual(
            summary["jobs_by_status"]["queued"], 1
        )

        self.assertEqual(summary["total_attempts"], 2)
        self.assertEqual(summary["retry_count"], 1)

        self.assertAlmostEqual(
            summary["total_attempt_duration_ms"], 200.0
        )
        self.assertAlmostEqual(
            summary["average_attempt_duration_ms"], 100.0
        )

    def test_error_code_sanitization(self):
        """Формирование и сохранение результатов анализа."""

        self.assertEqual(
            safe_error_code("DB_BUSY"),
            "DB_BUSY",
        )

        self.assertEqual(
            safe_error_code("Bearer secret-token-123"),
            "REDACTED_ERROR_CODE",
        )

        self.create_job("job-secret")

        self.attempts.start(
            "job-secret", 1, "corr-secret", "1.0"
        )

        self.attempts.finish(
            "job-secret",
            1,
            "failed",
            10.0,
            "Bearer secret-token-123",
        )

        report = collect_diagnostics(self.database)
        exported = json.dumps(report)

        self.assertNotIn("secret-token-123", exported)
        self.assertEqual(
            report["events"][0]["error_code"],
            "REDACTED_ERROR_CODE",
        )

    def test_export_json_and_jsonl(self):
        """Проверка корректности и ожидаемого поведения."""

        self.create_job("job-export")

        self.attempts.start(
            "job-export", 1, "corr-export", "1.0"
        )

        self.attempts.finish(
            "job-export", 1, "failed", 25.0, "DB_BUSY"
        )

        output = Path(self.temp_dir.name) / "logs"

        export_diagnostics(self.database, output)

        summary_path = output / "diagnostic_summary.json"
        logs_path = output / "diagnostic_logs.jsonl"

        self.assertTrue(summary_path.is_file())
        self.assertTrue(logs_path.is_file())

        summary = json.loads(
            summary_path.read_text(encoding="utf-8")
        )

        lines = logs_path.read_text(
            encoding="utf-8"
        ).splitlines()

        self.assertEqual(summary["total_jobs"], 1)
        self.assertEqual(len(lines), 1)

        event = json.loads(lines[0])

        self.assertEqual(event["job_id"], "job-export")
        self.assertEqual(event["attempt_no"], 1)
        self.assertEqual(event["error_code"], "DB_BUSY")
        self.assertEqual(event["duration_ms"], 25.0)

    def test_missing_database(self):
        """Работа с постоянным хранилищем SQLite и согласованностью данных."""

        missing = (
            Path(self.temp_dir.name) / "missing.sqlite3"
        )

        with self.assertRaises(FileNotFoundError):
            collect_diagnostics(missing)


if __name__ == "__main__":
    unittest.main()
