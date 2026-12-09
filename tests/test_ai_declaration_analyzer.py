"""Lab 1: preuve de connexion du troisieme analyseur au meme service."""

import unittest
from dataclasses import replace

from src.school.ai_declaration_analyzer import AIDeclarationAnalyzer
from src.school.analysis import AnalysisContext
from src.school.models import AIDeclaration
from src.school.parser import parse_submission
from src.school.registry import AnalysisService, AnalyzerRegistry


def submission():
    return parse_submission({
        "schema_version": 1,
        "submission_id": "ai-demo-001",
        "student_id": "student-demo-001",
        "assignment_id": "assignment-demo",
        "submitted_at": "2026-11-10T12:00:00+03:00",
        "text": "Example",
        "code": "raise RuntimeError('not executed')",
        "template_id": None,
        "ai_declaration": {
            "used": True,
            "verified_by_student": True,
            "tool": "ChatGPT",
            "purpose": "Study assistance",
        },
    })


class TestAIDeclarationAnalyzer(unittest.TestCase):
    def setUp(self):
        registry = AnalyzerRegistry()
        registry.register("ai-declaration", AIDeclarationAnalyzer)
        self.service = AnalysisService(registry)
        self.context = AnalysisContext(assignment={})

    def run_analyzer(self, s):
        return self.service.run("ai-declaration", s, self.context)

    def test_used_true_complete(self):
        s = submission()
        report = self.run_analyzer(s)
        self.assertIn("complete", report.rubric_feedback[0]["message"])
        self.assertEqual(report.analyzer_id, "ai-declaration")
        self.assertEqual(report.analyzer_version, "1.0")
        self.assertIsNone(report.rubric_feedback[0]["score"])

    def test_used_true_missing_tool(self):
        s = replace(submission(), ai_declaration=AIDeclaration(
            used=True, verified_by_student=True, tool="", purpose="Study"
        ))
        self.assertIn("tool name is missing", self.run_analyzer(s).rubric_feedback[0]["message"])

    def test_used_true_missing_purpose(self):
        s = replace(submission(), ai_declaration=AIDeclaration(
            used=True, verified_by_student=True, tool="ChatGPT", purpose="  "
        ))
        self.assertIn("purpose is missing", self.run_analyzer(s).rubric_feedback[0]["message"])

    def test_used_false_verified(self):
        s = replace(submission(), ai_declaration=AIDeclaration(
            used=False, verified_by_student=True, tool=None, purpose=None
        ))
        self.assertIn("No AI use", self.run_analyzer(s).rubric_feedback[0]["message"])

    def test_not_verified(self):
        s = replace(submission(), ai_declaration=AIDeclaration(
            used=False, verified_by_student=False
        ))
        self.assertIn("student verification is missing", self.run_analyzer(s).rubric_feedback[0]["message"])

    def test_does_not_change_submitted_code_or_create_decision(self):
        s = submission()
        report = self.run_analyzer(s)
        self.assertEqual(s.code, "raise RuntimeError('not executed')")
        self.assertNotIn("teacher_decision", report.__dict__)


if __name__ == "__main__":
    unittest.main()
