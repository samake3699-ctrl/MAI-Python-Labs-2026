"""Новый учебный plugin для контрактной проверки Python Core.

Работает только со строками; код студентов не исполняется.
"""

from __future__ import annotations

from .analysis import AnalysisContext, AnalysisReport
from .models import Submission


class KeywordAnalyzer:
    """Подсчитывает комментарии TODO в тексте присланного кода."""

    analyzer_id = "todo-keyword"
    analyzer_version = "1.0"

    def analyze(
        self,
        submission: Submission,
        context: AnalysisContext,
    ) -> AnalysisReport:
        # Считаем строки, содержащие слово TODO, без выполнения кода.
        count = sum(
            1 for line in submission.code.splitlines()
            if "TODO" in line
        )
        return AnalysisReport(
            analyzer_id=self.analyzer_id,
            analyzer_version=self.analyzer_version,
            submission_id=submission.submission_id,
            rubric_feedback=[
                {
                    "criterion": "todo_markers",
                    "score": None,
                    "message": f"Found {count} line(s) containing TODO.",
                }
            ],
        )
