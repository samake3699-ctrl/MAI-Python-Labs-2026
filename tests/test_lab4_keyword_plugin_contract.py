"""Новый plugin: регистрация, контракт и отсутствие исполнения кода."""

import unittest

from src.school.analysis import AnalysisContext, AnalysisReport
from src.school.keyword_plugin import KeywordAnalyzer
from src.school.parser import parse_submission
from src.school.registry import AnalysisService, AnalyzerRegistry


def make_submission(code: str):
    return parse_submission({
        "schema_version": 1,
        "submission_id": "plugin-test-001",
        "student_id": "student-test-001",
        "assignment_id": "assignment-test-001",
        "submitted_at": "2026-11-13T12:00:00+03:00",
        "text": "Synthetic submission for testing.",
        "code": code,
        "template_id": None,
        "ai_declaration": {
            "used": False,
            "verified_by_student": True,
            "tool": None,
            "purpose": None,
        },
    })


class TestKeywordPluginContract(unittest.TestCase):
    def setUp(self):
        self.registry = AnalyzerRegistry()
        self.registry.register("todo-keyword", KeywordAnalyzer)
        self.context = AnalysisContext(
            assignment={"assignment_id": "assignment-test-001"},
            templates={},
        )

    def test_registry_creates_new_plugin(self):
        created = self.registry.create("todo-keyword")
        self.assertIsInstance(created, KeywordAnalyzer)
        self.assertEqual(created.analyzer_version, "1.0")

    def test_service_uses_registered_plugin(self):
        submission = make_submission("# TODO first\nprint(1)\n# TODO second")
        report = AnalysisService(self.registry).run(
            "todo-keyword", submission, self.context
        )
        self.assertIsInstance(report, AnalysisReport)
        self.assertEqual(report.analyzer_id, "todo-keyword")
        self.assertEqual(report.submission_id, submission.submission_id)
        self.assertEqual(report.rubric_feedback[0]["criterion"], "todo_markers")
        self.assertIn("2 line(s)", report.rubric_feedback[0]["message"])
        self.assertIsNone(report.rubric_feedback[0]["score"])

    def test_student_code_not_executed(self):
        # Si une execution avait lieu, cette chaine pourrait provoquer une erreur.
        submission = make_submission("raise RuntimeError('never run')\n# TODO")
        original = submission.code
        report = AnalysisService(self.registry).run(
            "todo-keyword", submission, self.context
        )
        self.assertEqual(submission.code, original)
        self.assertIn("1 line(s)", report.rubric_feedback[0]["message"])

    def test_duplicate_plugin_id_is_rejected(self):
        with self.assertRaises(ValueError):
            self.registry.register("todo-keyword", KeywordAnalyzer)


if __name__ == "__main__":
    unittest.main()
