"""Lab 1 - analyse du caractere complet de la declaration IA (sans sanction)."""

from __future__ import annotations

from .analysis import AnalysisContext, AnalysisReport
from .models import Submission


class AIDeclarationAnalyzer:
    """Troisieme analyseur : ajouter au registre sans modifier le service."""

    analyzer_id = "ai-declaration"
    analyzer_version = "1.0"

    def analyze(
        self,
        submission: Submission,
        context: AnalysisContext,
    ) -> AnalysisReport:
        declaration = submission.ai_declaration
        problems: list[str] = []

        if not declaration.verified_by_student:
            problems.append("student verification is missing")

        if declaration.used:
            if not isinstance(declaration.tool, str) or not declaration.tool.strip():
                problems.append("AI tool name is missing")
            if not isinstance(declaration.purpose, str) or not declaration.purpose.strip():
                problems.append("AI purpose is missing")

        if problems:
            message = "Incomplete AI declaration: " + "; ".join(problems)
        elif declaration.used:
            message = "AI use declared and declaration is complete."
        else:
            message = "No AI use declared; declaration verified by student."

        return AnalysisReport(
            analyzer_id=self.analyzer_id,
            analyzer_version=self.analyzer_version,
            submission_id=submission.submission_id,
            rubric_feedback=[{
                "criterion": "ai_declaration_completeness",
                "score": None,
                "message": message,
            }],
        )
