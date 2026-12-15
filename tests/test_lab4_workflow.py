
"""Проверка корректности и ожидаемого поведения."""

import tempfile
import unittest

from pathlib import Path

from src.school.lab4_workflow import (
    SAMPLE,
    run_workflow,
)
from src.school.sqlite_jobs import SQLiteJobRepository
from src.school.sqlite_reports import SQLiteReportRepository
from src.school.teacher_decisions import (
    SQLiteTeacherDecisionRepository,
)


class TestLab4Workflow(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        self.database = (
            Path(self.temp_dir.name)
            / "workflow.sqlite3"
        )

    def test_full_workflow(self):
        result = run_workflow(self.database)

        self.assertEqual(
            result["status"],
            "succeeded",
        )

        self.assertTrue(result["report_saved"])
        self.assertTrue(result["analysis_created"])

        self.assertEqual(
            result["teacher_decisions"],
            1,
        )

        jobs = SQLiteJobRepository(self.database)
        reports = SQLiteReportRepository(
            self.database
        )

        self.assertEqual(jobs.count(), 1)
        self.assertEqual(reports.count(), 1)

        self.assertIsNotNone(
            reports.get(result["job_id"])
        )

        decisions = SQLiteTeacherDecisionRepository(
            self.database
        )

        self.assertEqual(decisions.count(), 1)

        # Представление студента не должно
        # Пояснение к реализации компонента.
        student = result["student_view"]

        self.assertNotIn("teacher_id", student)
        self.assertNotIn("rationale", student)

        self.assertEqual(
            student["teacher_outcome"],
            "needs_clarification",
        )

    def test_missing_submission_file(self):
        missing = (
            Path(self.temp_dir.name)
            / "missing.json"
        )

        with self.assertRaises(FileNotFoundError):
            run_workflow(
                self.database,
                missing,
            )

    def test_second_run_preserves_both_reports(self):
        first = run_workflow(
            self.database,
            SAMPLE,
        )

        second = run_workflow(
            self.database,
            SAMPLE,
        )

        self.assertNotEqual(
            first["job_id"],
            second["job_id"],
        )

        reports = SQLiteReportRepository(
            self.database
        )

        decisions = SQLiteTeacherDecisionRepository(
            self.database
        )

        self.assertEqual(reports.count(), 2)
        self.assertEqual(decisions.count(), 2)


if __name__ == "__main__":
    unittest.main()
