
"""Lab 4 : démonstration d'un analyseur défaillant."""

from __future__ import annotations

import argparse
from pathlib import Path
from uuid import uuid4

from .diagnostics import export_diagnostics
from .failures import PermanentAnalysisError
from .jobs import AnalysisJob
from .persistent_pipeline import PersistentAnalysisService
from .retry_policy import RetryPolicy


class FailingPlugin:
    """Analyseur de démonstration qui échoue."""

    analyzer_version = "1.0"

    def __init__(self):
        self.calls = 0

    def __call__(self) -> dict:
        self.calls += 1

        raise PermanentAnalysisError(
            "Données invalides pour cet analyseur",
            "PLUGIN_INVALID_DATA",
        )


class WorkingPlugin:
    """Analyseur de démonstration fonctionnel."""

    analyzer_version = "1.0"

    def __call__(self) -> dict:
        return {
            "review_required": False,
            "rubric_feedback": "Analyse terminee",
        }


def run_plugin_demo(
    database_path: str | Path,
    output_directory: str | Path,
) -> dict:
    """Exécuter deux analyses et exporter le diagnostic."""

    unique_id = uuid4().hex[:12]

    failed_job = AnalysisJob(
        job_id=f"lab4-failed-{unique_id}",
        submission_id=f"sub-failed-{unique_id}",
        submission_hash="demo-hash-failed",
        analyzer_id="failing-plugin",
        config_hash="config-v1",
    )

    healthy_job = AnalysisJob(
        job_id=f"lab4-success-{unique_id}",
        submission_id=f"sub-success-{unique_id}",
        submission_hash="demo-hash-success",
        analyzer_id="working-plugin",
        config_hash="config-v1",
    )

    failing_plugin = FailingPlugin()

    policy = RetryPolicy(
        max_attempts=3,
        base_delay=0.001,
        max_delay=0.01,
        jitter_ratio=0.0,
    )

    with PersistentAnalysisService(
        database_path,
        concurrency_limit=1,
        queue_limit=3,
        retry_policy=policy,
    ) as service:

        failed_future = service.submit(
            failed_job,
            failing_plugin,
        )

        healthy_future = service.submit(
            healthy_job,
            WorkingPlugin(),
        )

        try:
            failed_future.result(timeout=10)
        except PermanentAnalysisError:
            pass
        else:
            raise AssertionError(
                "Le plugin devait produire une erreur"
            )

        successful_result = healthy_future.result(
            timeout=10
        )

    diagnostics = export_diagnostics(
        database_path,
        output_directory,
    )

    return {
        "failed_job_id": failed_job.job_id,
        "successful_job_id": healthy_job.job_id,
        "failed_plugin_calls": failing_plugin.calls,
        "successful_result": successful_result,
        "summary": diagnostics["summary"],
    }


def main() -> None:
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--db",
        type=Path,
        default=Path("data/lab4/plugin_demo.sqlite3"),
    )

    parser.add_argument(
        "--out",
        type=Path,
        default=Path("data/lab4/diagnostics"),
    )

    args = parser.parse_args()

    result = run_plugin_demo(
        args.db,
        args.out,
    )

    print("Tache en echec :", result["failed_job_id"])
    print("Tache reussie :", result["successful_job_id"])
    print(
        "Appels du plugin defaillant :",
        result["failed_plugin_calls"],
    )
    print("Diagnostic exporte vers :", args.out)


if __name__ == "__main__":
    main()
