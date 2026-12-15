
"""Проверка корректности и ожидаемого поведения."""

import json
import subprocess
import sys
import tempfile
import unittest

from pathlib import Path

from src.school.lab3_cli import (
    make_parser,
    run_command,
)


class TestLab3CLI(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.folder = Path(self.temp.name)
        self.db = self.folder / "jobs.sqlite3"
        self.input = self.folder / "submission.json"

        self.payload = {
            "schema_version": 1,
            "submission_id": "sub-cli-001",
            "student_id": "student-demo",
            "assignment_id": "assignment-demo",
            "submitted_at": "2026-10-20T12:00:00+00:00",
            "text": "first line\nsecond line",
            "code": "print('example')",
            "template_id": None,
            "ai_declaration": {
                "used": False,
                "verified_by_student": True,
                "tool": None,
                "purpose": None,
            },
        }

        self.input.write_text(
            json.dumps(self.payload),
            encoding="utf-8",
        )

    def command(self, *args):
        arguments = make_parser().parse_args(
            ["--db", str(self.db), *args]
        )
        return run_command(arguments)

    def test_submit_and_duplicate(self):
        self.assertEqual(
            self.command(
                "submit", str(self.input)
            )["result"],
            "accepted",
        )
        self.assertEqual(
            self.command(
                "submit", str(self.input)
            )["result"],
            "duplicate",
        )

    def test_changed_submission_conflicts(self):
        self.command("submit", str(self.input))

        self.payload["text"] = "changed"
        self.input.write_text(
            json.dumps(self.payload),
            encoding="utf-8",
        )

        with self.assertRaisesRegex(
            ValueError, "CONFLICT"
        ):
            self.command("submit", str(self.input))

    def test_analyze_status_report(self):
        self.command("submit", str(self.input))

        result = self.command(
            "analyze",
            "sub-cli-001",
            "--key", "cli-1",
            "--job-id", "job-cli-1",
        )

        self.assertEqual(
            result["status"], "succeeded"
        )
        self.assertTrue(result["created"])

        self.assertEqual(
            self.command(
                "status", "job-cli-1"
            )["status"],
            "succeeded",
        )

        report = self.command(
            "report", "job-cli-1"
        )["report"]

        self.assertEqual(
            report["analyzer_id"], "length"
        )
        self.assertIn(
            "rubric_feedback", report
        )

    def test_repeated_key_reuses_existing_job(self):
        self.command("submit", str(self.input))

        self.command(
            "analyze",
            "sub-cli-001",
            "--key", "cli-1",
            "--job-id", "job-cli-1",
        )

        duplicate = self.command(
            "analyze",
            "sub-cli-001",
            "--key", "cli-1",
            "--job-id", "different-job",
        )

        self.assertEqual(
            duplicate["job_id"], "job-cli-1"
        )
        self.assertFalse(duplicate["created"])

    def test_same_key_new_attempt_conflicts(self):
        self.command("submit", str(self.input))

        self.command(
            "analyze",
            "sub-cli-001",
            "--key", "cli-1",
            "--job-id", "job-cli-1",
        )

        with self.assertRaises(ValueError):
            self.command(
                "analyze",
                "sub-cli-001",
                "--key", "cli-1",
                "--attempt", "2",
            )

    def test_unknown_submission(self):
        with self.assertRaisesRegex(
            ValueError, "Неизвестная"
        ):
            self.command(
                "analyze",
                "missing",
                "--key", "missing-key",
            )

    def test_result_visible_in_another_process(self):
        self.command("submit", str(self.input))

        self.command(
            "analyze",
            "sub-cli-001",
            "--key", "cli-1",
            "--job-id", "job-cli-1",
        )

        completed = subprocess.run(
            [
                sys.executable,
                "-m",
                "src.school.lab3_cli",
                "--db",
                str(self.db),
                "report",
                "job-cli-1",
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=15,
        )

        data = json.loads(completed.stdout)

        self.assertEqual(
            data["report"]["analyzer_id"],
            "length",
        )


if __name__ == "__main__":
    unittest.main()
