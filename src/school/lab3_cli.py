
"""CLI du Lab 3 : submit, analyze, status, report."""

from __future__ import annotations

import argparse
import json
import uuid

from dataclasses import asdict
from pathlib import Path

from .analysis import AnalysisContext
from .analyzers import LengthAnalyzer
from .hashing import submission_hash
from .jobs import AnalysisJob
from .parser import parse_submission
from .persistent_pipeline import PersistentAnalysisService
from .sqlite_jobs import SQLiteJobRepository
from .sqlite_reports import SQLiteReportRepository
from .sqlite_submissions import SQLiteSubmissionRepository
from .validation import validate_submission


def run_command(args: argparse.Namespace) -> dict:

    if args.command == "submit":
        data = json.loads(
            args.file.read_text(encoding="utf-8")
        )

        submission = parse_submission(data)
        errors = validate_submission(submission)

        if errors:
            raise ValueError(
                "; ".join(
                    f"{e.field}: {e.message}"
                    for e in errors
                )
            )

        status = SQLiteSubmissionRepository(
            args.db
        ).add(submission)

        if status == "conflict":
            raise ValueError(
                "CONFLICT: submission_id déjà utilisé "
                "pour un contenu différent"
            )

        return {
            "submission_id": submission.submission_id,
            "result": status,
        }

    if args.command == "analyze":
        submission = SQLiteSubmissionRepository(
            args.db
        ).get(args.submission_id)

        if submission is None:
            raise ValueError(
                f"Soumission inconnue : {args.submission_id}"
            )

        if args.analyzer != "length":
            raise ValueError(
                f"Analyseur inconnu : {args.analyzer}"
            )

        job = AnalysisJob(
            job_id=args.job_id or str(uuid.uuid4()),
            submission_id=submission.submission_id,
            submission_hash=submission_hash(submission),
            analyzer_id=args.analyzer,
            config_hash="length-1.0-default",
            attempt_no=args.attempt,
        )

        with PersistentAnalysisService(args.db) as service:

            registration, future = (
                service.submit_idempotent(
                    args.key,
                    job,
                    lambda: asdict(
                        LengthAnalyzer().analyze(
                            submission,
                            AnalysisContext(assignment={}),
                        )
                    ),
                )
            )

            if future is not None:
                future.result(timeout=args.timeout)

            saved = service.jobs.get(
                registration.job_id
            )

            return {
                "job_id": registration.job_id,
                "created": registration.created,
                "status": saved.status.value,
            }

    if args.command == "status":
        job = SQLiteJobRepository(
            args.db
        ).get(args.job_id)

        if job is None:
            raise ValueError(
                f"Tâche inconnue : {args.job_id}"
            )

        return {
            "job_id": job.job_id,
            "submission_id": job.submission_id,
            "status": job.status.value,
            "attempt_no": job.attempt_no,
            "error": job.error,
        }

    if args.command == "report":
        report = SQLiteReportRepository(
            args.db
        ).get(args.job_id)

        if report is None:
            raise ValueError(
                f"Aucun rapport pour : {args.job_id}"
            )

        return {
            "job_id": args.job_id,
            "report": report["result"],
        }

    raise ValueError(
        f"Commande inconnue : {args.command}"
    )


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Lab 3 - CLI persistante"
    )

    parser.add_argument(
        "--db",
        type=Path,
        default=Path("data/lab3/jobs.sqlite3"),
    )

    commands = parser.add_subparsers(
        dest="command",
        required=True,
    )

    submit = commands.add_parser("submit")
    submit.add_argument("file", type=Path)

    analyze = commands.add_parser("analyze")
    analyze.add_argument("submission_id")
    analyze.add_argument("--key", required=True)
    analyze.add_argument("--job-id", default=None)
    analyze.add_argument(
        "--analyzer",
        default="length",
        choices=["length"],
    )
    analyze.add_argument(
        "--attempt", type=int, default=1
    )
    analyze.add_argument(
        "--timeout", type=float, default=30.0
    )

    status = commands.add_parser("status")
    status.add_argument("job_id")

    report = commands.add_parser("report")
    report.add_argument("job_id")

    return parser


def main(argv: list[str] | None = None) -> None:
    args = make_parser().parse_args(argv)

    try:
        output = run_command(args)

    except (ValueError, OSError) as error:
        print(
            json.dumps(
                {"error": str(error)},
                ensure_ascii=False,
            )
        )
        raise SystemExit(2) from error

    print(
        json.dumps(
            output,
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
