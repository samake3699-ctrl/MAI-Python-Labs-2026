"""Demonstration simple demandee lors de la soutenance du Lab 1."""

from src.school.ai_declaration_analyzer import AIDeclarationAnalyzer
from src.school.analysis import AnalysisContext
from src.school.parser import parse_submission
from src.school.registry import AnalyzerRegistry, AnalysisService
from src.school.timing import measure_time


def main() -> None:
    submission = parse_submission({
        "schema_version": 1,
        "submission_id": "defense-lab1-001",
        "student_id": "student-demo",
        "assignment_id": "assignment-demo",
        "submitted_at": "2026-10-10T12:00:00+03:00",
        "text": "Synthetic student note",
        "code": "print('Hello')",
        "template_id": None,
        "ai_declaration": {
            "used": True,
            "verified_by_student": True,
            "tool": "ChatGPT",
            "purpose": "Study and code review",
        },
    })

    registry = AnalyzerRegistry()
    registry.register("ai-declaration", AIDeclarationAnalyzer)
    service = AnalysisService(registry)
    context = AnalysisContext(assignment={})

    @measure_time(lambda name, ms: print(f"Duration {name}: {ms:.4f} ms"))
    def analyze():
        return service.run("ai-declaration", submission, context)

    report = analyze()
    print("Analyzer ID:", report.analyzer_id)
    print("Analyzer version:", report.analyzer_version)
    print("Feedback:", report.rubric_feedback[0]["message"])
    print("Student code unchanged:", submission.code == "print('Hello')")
    print("No TeacherDecision created:", "teacher_decision" not in report.__dict__)


if __name__ == "__main__":
    main()
