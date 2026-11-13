
"""Tests des decisions humaines du Lab 4."""

import sqlite3
import tempfile
import unittest

from datetime import datetime, timezone
from pathlib import Path

from src.school.jobs import AnalysisJob, JobStatus
from src.school.sqlite_jobs import SQLiteJobRepository
from src.school.sqlite_reports import SQLiteReportRepository
from src.school.teacher_decisions import (
    TeacherDecision,
    SQLiteTeacherDecisionRepository,
)


class TestTeacherDecisions(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        self.database = (
            Path(self.temp_dir.name) / "teacher.sqlite3"
        )

        self.report_id = "teacher-job-001"

        jobs = SQLiteJobRepository(self.database)
        reports = SQLiteReportRepository(self.database)

        job = AnalysisJob(
            job_id=self.report_id,
            submission_id="teacher-sub-001",
            submission_hash="hash-001",
            analyzer_id="demo",
            config_hash="config-v1",
        )

        jobs.add(job)
        job.transition(JobStatus.RUNNING)
        jobs.update_status(job)

        reports.complete_success(
            self.report_id,
            {"review_required": True},
        )

        self.repository = SQLiteTeacherDecisionRepository(
            self.database
        )

    def make_decision(
        self,
        decision_id="decision-001",
        outcome="needs_clarification",
        rationale="Explication necessaire",
        report_id=None,
    ):
        return TeacherDecision(
            decision_id=decision_id,
            report_id=report_id or self.report_id,
            teacher_id="teacher-001",
            outcome=outcome,
            rationale=rationale,
        )

    def test_save_and_reopen_decision(self):
        decision = self.make_decision()

        self.repository.add(decision)

        reopened = SQLiteTeacherDecisionRepository(
            self.database
        )

        saved = reopened.get("decision-001")

        self.assertEqual(saved, decision)

    def test_policy_violation_requires_rationale(self):
        with self.assertRaises(ValueError):
            self.make_decision(
                outcome="policy_violation",
                rationale="   ",
            )

        self.assertEqual(self.repository.count(), 0)

    def test_policy_violation_with_rationale(self):
        decision = self.make_decision(
            outcome="policy_violation",
            rationale="Violation confirmee par le professeur",
        )

        self.repository.add(decision)

        saved = self.repository.get("decision-001")

        self.assertEqual(
            saved.outcome,
            "policy_violation",
        )

        self.assertTrue(saved.rationale.strip())

    def test_two_decisions_preserve_history(self):
        first = TeacherDecision(
            decision_id="decision-001",
            report_id=self.report_id,
            teacher_id="teacher-001",
            outcome="needs_clarification",
            rationale="Demander une explication",
            created_at=datetime(
                2026, 11, 13, 12, 0,
                tzinfo=timezone.utc,
            ),
        )

        second = TeacherDecision(
            decision_id="decision-002",
            report_id=self.report_id,
            teacher_id="teacher-002",
            outcome="no_issue",
            rationale="Explication acceptee",
            created_at=datetime(
                2026, 11, 13, 12, 1,
                tzinfo=timezone.utc,
            ),
        )

        self.repository.add(first)
        self.repository.add(second)

        history = self.repository.list_for_report(
            self.report_id
        )

        self.assertEqual(len(history), 2)

        self.assertEqual(
            [item.decision_id for item in history],
            ["decision-001", "decision-002"],
        )

        self.assertEqual(self.repository.count(), 2)

    def test_invalid_outcome(self):
        with self.assertRaises(ValueError):
            self.make_decision(
                outcome="automatic_penalty"
            )

    def test_missing_report_rejected(self):
        decision = self.make_decision(
            report_id="unknown-report"
        )

        with self.assertRaises(sqlite3.IntegrityError):
            self.repository.add(decision)

    def test_duplicate_decision_rejected(self):
        decision = self.make_decision()

        self.repository.add(decision)

        with self.assertRaises(sqlite3.IntegrityError):
            self.repository.add(decision)

        self.assertEqual(self.repository.count(), 1)

    def test_report_does_not_create_teacher_decision(self):
        # Le rapport automatique existe deja dans setUp.
        # Aucune decision humaine ne doit etre creee.
        self.assertEqual(self.repository.count(), 0)

        history = self.repository.list_for_report(
            self.report_id
        )

        self.assertEqual(history, [])


if __name__ == "__main__":
    unittest.main()
