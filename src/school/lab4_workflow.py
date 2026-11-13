
"""Scenario complet et demonstratif du Lab 4."""

from __future__ import annotations

import json
import os
import subprocess
import sys

from pathlib import Path
from uuid import uuid4

from .sqlite_reports import SQLiteReportRepository
from .teacher_decisions import SQLiteTeacherDecisionRepository


PROJECT_ROOT = Path(__file__).resolve().parents[2]

SAMPLE = (
    Path(__file__).resolve().parent
    / "examples"
    / "demo_submission.json"
)


def call_cli(
    module: str,
    database: Path,
    *arguments: str,
) -> dict | list:
    """Executer une commande de notre application."""

    environment = os.environ.copy()
    environment["PYTHONIOENCODING"] = "utf-8"

    command = [
        sys.executable,
        "-m",
        module,
        "--db",
        str(database),
        *arguments,
    ]

    completed = subprocess.run(
        command,
        cwd=PROJECT_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )

    if completed.returncode != 0:
        raise RuntimeError(
            "Commande en echec : "
            + " ".join(command)
            + "\n"
            + completed.stderr
        )

    return json.loads(completed.stdout)


def run_workflow(
    database_path: str | Path,
    submission_path: str | Path = SAMPLE,
) -> dict:
    """Soumission, analyse, decision et retour etudiant."""

    database = Path(database_path).resolve()
    source = Path(submission_path).resolve()

    if not source.is_file():
        raise FileNotFoundError(source)

    database.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    unique_id = uuid4().hex[:12]
    job_id = f"lab4-workflow-{unique_id}"
    request_key = f"request-{unique_id}"
    decision_id = f"decision-{unique_id}"

    # 1. Etudiant : soumission deja validee
    # par notre CLI du Lab 3.
    submission = call_cli(
        "src.school.lab3_cli",
        database,
        "submit",
        str(source),
    )

    submission_id = submission["submission_id"]

    # 2. Systeme : analyse et enregistrement.
    analysis = call_cli(
        "src.school.lab3_cli",
        database,
        "analyze",
        submission_id,
        "--key",
        request_key,
        "--job-id",
        job_id,
    )

    status = call_cli(
        "src.school.lab3_cli",
        database,
        "status",
        job_id,
    )

    # Verifier aussi la commande de lecture
    # du rapport dans une nouvelle session CLI.
    call_cli(
        "src.school.lab3_cli",
        database,
        "report",
        job_id,
    )

    saved_report = SQLiteReportRepository(
        database
    ).get(job_id)

    if saved_report is None:
        raise RuntimeError(
            "Le rapport final est introuvable"
        )

    # 3. Professeur : decision humaine.
    decision = call_cli(
        "src.school.lab4_cli",
        database,
        "teacher-decide",
        job_id,
        "--decision-id",
        decision_id,
        "--teacher-id",
        "teacher-demo",
        "--outcome",
        "needs_clarification",
        "--rationale",
        "Verification pedagogique necessaire",
    )

    history = call_cli(
        "src.school.lab4_cli",
        database,
        "teacher-history",
        job_id,
    )

    # 4. Vue etudiant :
    # Retour limite aux champs pedagogiques.
    # Ne jamais exposer teacher_id
    # ou la justification interne du professeur.
    result = saved_report["result"]

    student_view = {
        "submission_id": submission_id,
        "job_id": job_id,
        "status": status["status"],
        "review_required": result.get(
            "review_required"
        ),
        "rubric_feedback": result.get(
            "rubric_feedback"
        ),
        "teacher_outcome": decision["outcome"],
    }

    # Controle supplementaire
    repository = SQLiteTeacherDecisionRepository(
        database
    )

    if repository.get(decision_id) is None:
        raise RuntimeError(
            "Decision du professeur non sauvegardee"
        )

    return {
        "submission_id": submission_id,
        "job_id": job_id,
        "analysis_created": analysis["created"],
        "status": status["status"],
        "report_saved": True,
        "teacher_decisions": len(history),
        "student_view": student_view,
    }


def main() -> None:
    database = (
        Path.cwd()
        / "data/lab4/end_to_end_demo.sqlite3"
    )

    result = run_workflow(database)

    print(
        json.dumps(
            result,
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
