"""Lab 3: demonstration CLI des statuts d'un lot borne de jobs."""

from __future__ import annotations

import argparse
import json
from concurrent.futures import Future

from .executor import BoundedJobExecutor
from .jobs import AnalysisJob


def run_batch(jobs_count: int = 20, workers: int = 3, queue: int = 5, fail_every: int = 0) -> dict:
    if jobs_count < 1 or workers < 1 or queue < 0 or fail_every < 0:
        raise ValueError("Invalid batch configuration")

    records: list[AnalysisJob] = []

    def analyzer(index: int) -> dict:
        if fail_every and index % fail_every == 0:
            raise ValueError("Simulated analyzer failure")
        return {"item": index, "review_required": False}

    with BoundedJobExecutor(concurrency_limit=workers, queue_limit=queue) as executor:
        # Soumettre par paquets de workers pour respecter les limites sans sommeil arbitraire.
        for start in range(1, jobs_count + 1, workers):
            submitted: list[Future] = []
            for index in range(start, min(start + workers, jobs_count + 1)):
                job = AnalysisJob(
                    job_id=f"demo-batch-{index:03d}",
                    submission_id=f"demo-sub-{index:03d}",
                    submission_hash=f"synthetic-hash-{index:03d}",
                    analyzer_id="demo-batch",
                    config_hash="config-v1",
                )
                records.append(job)
                submitted.append(executor.submit(job, lambda i=index: analyzer(i)))

            for future in submitted:
                try:
                    future.result()
                except ValueError:
                    # Une erreur n'interrompt pas les autres jobs (collect-errors).
                    pass

    return {
        "requested": jobs_count,
        "workers_limit": workers,
        "queue_limit": queue,
        "jobs": [{"job_id": job.job_id, "status": job.status.value} for job in records],
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Lab 3: batch executor CLI")
    parser.add_argument("--jobs", type=int, default=20)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--queue", type=int, default=5)
    parser.add_argument("--fail-every", type=int, default=0)
    args = parser.parse_args(argv)
    print(json.dumps(run_batch(args.jobs, args.workers, args.queue, args.fail_every), indent=2))


if __name__ == "__main__":
    main()
