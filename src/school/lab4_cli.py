
"""Пояснение к реализации компонента."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys

from pathlib import Path

from .diagnostics import export_diagnostics
from .lab4_recovery import recover_lab4_pipeline
from .sqlite_attempts import SQLiteAttemptRepository
from .sqlite_jobs import SQLiteJobRepository
from .sqlite_reports import SQLiteReportRepository
from .teacher_decisions import (
    TeacherDecision,
    SQLiteTeacherDecisionRepository,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Лабораторная работа 4: диагностика, восстановление и решения преподавателя"
    )

    parser.add_argument(
        "--db",
        type=Path,
        default=Path("data/lab4/plugin_demo.sqlite3"),
    )

    commands = parser.add_subparsers(
        dest="command",
        required=True,
    )

    # Пояснение к реализации компонента.

    status_cmd = commands.add_parser("status")
    status_cmd.add_argument("job_id")

    attempts_cmd = commands.add_parser("attempts")
    attempts_cmd.add_argument("job_id")

    diagnostic_cmd = commands.add_parser("diagnostics")
    diagnostic_cmd.add_argument(
        "--out",
        type=Path,
        default=Path("data/lab4/diagnostics"),
    )

    recovery_cmd = commands.add_parser("recover")
    recovery_cmd.add_argument(
        "--confirm-no-workers",
        action="store_true",
    )

    # Пояснение к реализации компонента.

    teacher_cmd = commands.add_parser("teacher-decide")

    teacher_cmd.add_argument("report_id")
    teacher_cmd.add_argument("--decision-id", required=True)
    teacher_cmd.add_argument("--teacher-id", required=True)
    teacher_cmd.add_argument(
        "--outcome",
        required=True,
        choices=[
            "no_issue",
            "needs_clarification",
            "policy_violation",
        ],
    )
    teacher_cmd.add_argument("--rationale", default="")

    history_cmd = commands.add_parser("teacher-history")
    history_cmd.add_argument("report_id")

    args = parser.parse_args(argv)

    if not args.db.is_file():
        print(
            f"Base SQLite introuvable : {args.db}",
            file=sys.stderr,
        )
        return 2

    if args.command == "recover":
        if not args.confirm_no_workers:
            print(
                "Подтвердите отсутствие активных workers.",
                file=sys.stderr,
            )
            return 2

        result = recover_lab4_pipeline(args.db)

    elif args.command == "diagnostics":
        report = export_diagnostics(
            args.db,
            args.out,
        )
        result = report["summary"]

    elif args.command == "status":
        jobs = SQLiteJobRepository(args.db)
        job = jobs.get(args.job_id)

        if job is None:
            print("Задание не найдено", file=sys.stderr)
            return 2

        reports = SQLiteReportRepository(args.db)
        attempts = SQLiteAttemptRepository(args.db)

        result = {
            "job_id": job.job_id,
            "status": job.status.value,
            "attempts": attempts.count_for_job(
                job.job_id
            ),
            "has_report": (
                reports.get(job.job_id) is not None
            ),
        }

    elif args.command == "attempts":
        jobs = SQLiteJobRepository(args.db)

        if jobs.get(args.job_id) is None:
            print("Задание не найдено", file=sys.stderr)
            return 2

        attempts = SQLiteAttemptRepository(args.db)
        result = attempts.list_for_job(args.job_id)

    elif args.command == "teacher-decide":
        reports = SQLiteReportRepository(args.db)

        if reports.get(args.report_id) is None:
            print("Отчёт не найден", file=sys.stderr)
            return 2

        try:
            decision = TeacherDecision(
                decision_id=args.decision_id,
                report_id=args.report_id,
                teacher_id=args.teacher_id,
                outcome=args.outcome,
                rationale=args.rationale,
            )

            repository = SQLiteTeacherDecisionRepository(
                args.db
            )

            repository.add(decision)

        except (ValueError, sqlite3.IntegrityError) as exc:
            print(
                f"Decision refusee : {exc}",
                file=sys.stderr,
            )
            return 2

        result = {
            "decision_id": decision.decision_id,
            "report_id": decision.report_id,
            "teacher_id": decision.teacher_id,
            "outcome": decision.outcome,
            "created_at": decision.created_at.isoformat(),
        }

    elif args.command == "teacher-history":
        reports = SQLiteReportRepository(args.db)

        if reports.get(args.report_id) is None:
            print("Отчёт не найден", file=sys.stderr)
            return 2

        repository = SQLiteTeacherDecisionRepository(
            args.db
        )

        decisions = repository.list_for_report(
            args.report_id
        )

        result = [
            {
                "decision_id": item.decision_id,
                "report_id": item.report_id,
                "teacher_id": item.teacher_id,
                "outcome": item.outcome,
                "rationale": item.rationale,
                "created_at": item.created_at.isoformat(),
            }
            for item in decisions
        ]

    else:
        parser.error("Commande Неизвестная")

    print(
        json.dumps(
            result,
            ensure_ascii=False,
            indent=2,
        )
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
