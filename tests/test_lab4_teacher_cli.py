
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
from src.school.sqlite_reports import SQLiteReportRepository
from src.school.teacher_decisions import (
    SQLiteTeacherDecisionRepository,
)


class TestLab4TeacherCLI(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        self.database = (
            Path(self.temp_dir.name) / "teacher_cli.sqlite3"
        )

        jobs = SQLiteJobRepository(self.database)
        reports = SQLiteReportRepository(self.database)

        job = AnalysisJob(
            job_id="teacher-job-001",
            submission_id="teacher-sub-001",
            submission_hash="teacher-hash-001",
            analyzer_id="demo",
            config_hash="config-v1",
        )

        jobs.add(job)
        job.transition(JobStatus.RUNNING)
        jobs.update_status(job)

        reports.complete_success(
            job.job_id,
            {
                "review_required": True,
                "rubric_feedback": "Verification necessaire",
            },
        )

        self.repository = SQLiteTeacherDecisionRepository(
            self.database
        )

    def run_cli(self, *arguments):
        stdout = io.StringIO()
        stderr = io.StringIO()

        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main([
                "--db",
                str(self.database),
                *arguments,
            ])

        result = (
            json.loads(stdout.getvalue())
            if stdout.getvalue().strip()
            else None
        )

        return code, result, stderr.getvalue()

    def create_decision(
        self,
        decision_id="decision-001",
        outcome="needs_clarification",
        rationale="Explication demandee",
    ):
        return self.run_cli(
            "teacher-decide",
            "teacher-job-001",
            "--decision-id",
            decision_id,
            "--teacher-id",
            "teacher-001",
            "--outcome",
            outcome,
            "--rationale",
            rationale,
        )

    def test_teacher_can_record_decision(self):
        code, result, error = self.create_decision()

        self.assertEqual(code, 0)
        self.assertEqual(error, "")
        self.assertEqual(
            result["outcome"],
            "needs_clarification",
        )

        saved = self.repository.get("decision-001")
        self.assertIsNotNone(saved)

    def test_two_decisions_preserve_history(self):
        self.create_decision("decision-001")
        self.create_decision(
            "decision-002",
            "no_issue",
            "Explication acceptee",
        )

        code, history, error = self.run_cli(
            "teacher-history",
            "teacher-job-001",
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")
        self.assertEqual(len(history), 2)
        self.assertEqual(
            {item["outcome"] for item in history},
            {"needs_clarification", "no_issue"},
        )

    def test_violation_without_rationale_rejected(self):
        code, result, error = self.create_decision(
            outcome="policy_violation",
            rationale="   ",
        )

        self.assertEqual(code, 2)
        self.assertIsNone(result)
        self.assertIn("Decision refusee", error)
        self.assertEqual(self.repository.count(), 0)

    def test_violation_with_rationale_accepted(self):
        code, result, error = self.create_decision(
            outcome="policy_violation",
            rationale="Причина подтверждена преподавателем",
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")
        self.assertEqual(
            result["outcome"],
            "policy_violation",
        )

    def test_missing_report_rejected(self):
        code, result, error = self.run_cli(
            "teacher-decide",
            "unknown-report",
            "--decision-id",
            "decision-404",
            "--teacher-id",
            "teacher-001",
            "--outcome",
            "no_issue",
        )

        self.assertEqual(code, 2)
        self.assertIsNone(result)
        self.assertIn("Отчёт не найден", error)

    def test_duplicate_decision_rejected(self):
        self.create_decision("decision-001")

        code, result, error = self.create_decision(
            "decision-001"
        )

        self.assertEqual(code, 2)
        self.assertIsNone(result)
        self.assertEqual(self.repository.count(), 1)

    def test_analyzer_does_not_create_decision(self):
        self.assertEqual(self.repository.count(), 0)

        code, history, error = self.run_cli(
            "teacher-history",
            "teacher-job-001",
        )

        self.assertEqual(code, 0)
        self.assertEqual(history, [])


if __name__ == "__main__":
    unittest.main()
