
"""Работа с постоянным хранилищем SQLite и согласованностью данных."""

import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from src.school.hashing import submission_hash
from src.school.jobs import AnalysisJob
from src.school.models import AIDeclaration, Submission
from src.school.sqlite_jobs import SQLiteJobRepository
from src.school.sqlite_submissions import (
    SQLiteSubmissionRepository,
)


def sample_submission(
    submission_id="sub-001",
    code="print('Bonjour')",
):
    return Submission(
        schema_version=1,
        submission_id=submission_id,
        student_id="student-001",
        assignment_id="tp-001",
        submitted_at=datetime(
            2026, 10, 21, 12, 0,
            tzinfo=timezone.utc,
        ),
        ai_declaration=AIDeclaration(
            used=False,
            verified_by_student=True,
        ),
        text="",
        code=code,
        template_id=None,
    )


class TestSQLiteSubmissions(unittest.TestCase):

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)

        self.path = (
            Path(temporary.name) / "jobs.sqlite3"
        )

        self.repo = SQLiteSubmissionRepository(
            self.path
        )

    def test_save_and_restore_complete_submission(self):
        item = sample_submission()

        self.assertEqual(
            self.repo.add(item),
            "accepted",
        )

        self.assertEqual(
            self.repo.get(item.submission_id),
            item,
        )

        self.assertEqual(
            self.repo.get_hash(item.submission_id),
            submission_hash(item),
        )

    def test_survives_reopening(self):
        self.repo.add(sample_submission())

        reopened = SQLiteSubmissionRepository(
            self.path
        )

        self.assertEqual(reopened.count(), 1)
        self.assertEqual(
            reopened.get("sub-001").code,
            "print('Bonjour')",
        )

    def test_same_identifier_and_content_is_duplicate(self):
        item = sample_submission()

        self.assertEqual(self.repo.add(item), "accepted")
        self.assertEqual(self.repo.add(item), "duplicate")
        self.assertEqual(self.repo.count(), 1)

    def test_same_identifier_and_changed_content_is_conflict(self):
        original = sample_submission()

        self.repo.add(original)

        altered = replace(
            original,
            code="print('Изменено')",
        )

        self.assertEqual(
            self.repo.add(altered),
            "conflict",
        )

        self.assertEqual(
            self.repo.get("sub-001"),
            original,
        )

    def test_different_identifier_is_new_submission(self):
        self.assertEqual(
            self.repo.add(sample_submission()),
            "accepted",
        )

        self.assertEqual(
            self.repo.add(sample_submission("sub-002")),
            "accepted",
        )

        self.assertEqual(self.repo.count(), 2)

    def test_invalid_submission_is_rejected(self):
        invalid = sample_submission(code="")

        with self.assertRaises(ValueError):
            self.repo.add(invalid)

        self.assertEqual(self.repo.count(), 0)

    def test_unknown_submission_returns_none(self):
        self.assertIsNone(self.repo.get("missing"))
        self.assertIsNone(self.repo.get_hash("missing"))

    def test_jobs_and_submissions_share_database(self):
        submission = sample_submission()
        self.repo.add(submission)

        jobs = SQLiteJobRepository(self.path)

        job = AnalysisJob(
            job_id="job-1",
            submission_id=submission.submission_id,
            submission_hash=submission_hash(submission),
            analyzer_id="stub",
            config_hash="config-1",
        )

        jobs.add(job)

        self.assertEqual(
            jobs.get("job-1").submission_hash,
            self.repo.get_hash("sub-001"),
        )

        self.assertEqual(
            self.repo.get("sub-001"),
            submission,
        )


if __name__ == "__main__":
    unittest.main()
