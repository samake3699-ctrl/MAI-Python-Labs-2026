
"""Работа с постоянным хранилищем SQLite и согласованностью данных."""

from __future__ import annotations

import argparse
import json
import statistics
import tempfile
import threading
import time

from concurrent.futures import FIRST_COMPLETED, Future, wait
from pathlib import Path

from .executor import QueueFullError
from .jobs import AnalysisJob
from .persistent_pipeline import PersistentAnalysisService


def run_batch(
    database_path: str | Path,
    *,
    jobs_count: int,
    workers: int,
    queue_limit: int,
    delay_seconds: float,
    fail_every: int,
) -> dict:
    """Управление заданиями и ограничением конкурентного выполнения."""

    if (
        jobs_count < 1
        or workers < 1
        or queue_limit < 0
        or delay_seconds < 0
        or fail_every < 0
    ):
        raise ValueError("Некорректные параметры нагрузки")

    lock = threading.Lock()

    active = 0
    max_active = 0

    futures: set[Future] = set()

    successes = 0
    failures = 0
    backpressure_events = 0

    def analyze(index: int) -> dict:
        """Управление временем выполнения и остановкой операций."""

        nonlocal active, max_active

        with lock:
            active += 1
            max_active = max(max_active, active)

        try:
            time.sleep(delay_seconds)

            if (
                fail_every
                and (index + 1) % fail_every == 0
            ):
                raise ValueError(
                    f"Смоделированная ошибка: задание {index + 1}"
                )

            return {
                "index": index,
                "score": (index % 10) / 10,
            }

        finally:
            with lock:
                active -= 1

    def collect_completed(done: set[Future]) -> None:
        """Проверка ошибок и обработка исключений."""

        nonlocal successes, failures

        for future in done:
            try:
                future.result()
                successes += 1

            except ValueError as exc:
                if not str(exc).startswith(
                    "Смоделированная ошибка"
                ):
                    raise

                failures += 1

    with PersistentAnalysisService(
        database_path,
        concurrency_limit=workers,
        queue_limit=queue_limit,
    ) as service:

        started = time.perf_counter()
        capacity = workers + queue_limit

        for index in range(jobs_count):

            job = AnalysisJob(
                job_id=f"bench-{index:06d}",
                submission_id=f"synthetic-{index:06d}",
                submission_hash=(
                    f"synthetic-hash-{index:06d}"
                ),
                analyzer_id="delayed-stub",
                config_hash="benchmark-v1",
            )

            while True:

                if len(futures) >= capacity:
                    done, futures = wait(
                        futures,
                        return_when=FIRST_COMPLETED,
                    )

                    collect_completed(done)

                try:
                    future = service.submit(
                        job,
                        lambda i=index: analyze(i),
                    )

                    futures.add(future)
                    break

                except QueueFullError:
                    # Пояснение к реализации компонента.
                    # Пояснение к реализации компонента.
                    backpressure_events += 1
                    time.sleep(0.002)

        while futures:
            done, futures = wait(
                futures,
                return_when=FIRST_COMPLETED,
            )

            collect_completed(done)

        service.shutdown()

        elapsed = time.perf_counter() - started

        audit = service.state_inspector.audit()

    if active != 0:
        raise AssertionError(
            "Некоторые анализы ещё выполняются"
        )

    if not audit["consistent"]:
        raise AssertionError(
            f"Несогласованное состояние базы: {audit['problems']}"
        )

    if (
        successes + failures != jobs_count
        or audit["reports"] != successes
        or audit["statuses"]["succeeded"] != successes
        or audit["statuses"]["failed"] != failures
        or audit["jobs"] != jobs_count
    ):
        raise AssertionError(
            "Результаты не согласуются с SQLite"
        )

    return {
        "jobs": jobs_count,
        "workers": workers,
        "queue_limit": queue_limit,
        "wall_seconds": elapsed,
        "throughput_jobs_per_second": (
            jobs_count / elapsed
        ),
        "succeeded": successes,
        "failed": failures,
        "reports_saved": audit["reports"],
        "max_active_analyzers": max_active,
        "backpressure_events": backpressure_events,
        "sqlite_consistent": True,
    }


def benchmark_delayed(
    *,
    jobs_count: int = 30,
    delay_seconds: float = 0.05,
    concurrent_workers: int = 3,
    queue_limit: int = 5,
    repeats: int = 3,
    fail_every: int = 10,
) -> dict:
    """Измерение и сравнение производительности."""

    if (
        jobs_count < 1
        or delay_seconds < 0
        or concurrent_workers < 1
        or queue_limit < 0
        or repeats < 1
        or fail_every < 0
    ):
        raise ValueError(
            "Некорректные параметры benchmark"
        )

    modes = (
        ("sequential", 1, 0),
        ("threads", concurrent_workers, queue_limit),
    )

    rows = []

    with tempfile.TemporaryDirectory() as folder:

        for name, workers, backlog in modes:

            runs = []

            for repetition in range(1, repeats + 1):

                db = (
                    Path(folder)
                    / f"{name}-{repetition}.sqlite3"
                )

                item = run_batch(
                    db,
                    jobs_count=jobs_count,
                    workers=workers,
                    queue_limit=backlog,
                    delay_seconds=delay_seconds,
                    fail_every=fail_every,
                )

                runs.append(item)

                print(
                    f"{name} {repetition}/{repeats} | "
                    f"{item['wall_seconds']:.3f} s | "
                    f"{item['throughput_jobs_per_second']:.1f} jobs/s | "
                    f"{item['failed']} ошибок | "
                    f"max={item['max_active_analyzers']}",
                    flush=True,
                )

            times = [
                item["wall_seconds"]
                for item in runs
            ]

            throughputs = [
                item["throughput_jobs_per_second"]
                for item in runs
            ]

            rows.append({
                "mode": name,
                "workers": workers,
                "runs": runs,
                "wall_mean_seconds": statistics.mean(
                    times
                ),
                "wall_median_seconds": statistics.median(
                    times
                ),
                "throughput_mean_jobs_per_second": (
                    statistics.mean(throughputs)
                ),
            })

    return {
        "workload": (
            "Симуляция ожидания I/O, детерминированные ошибки "
            "и хранение SQLite"
        ),
        "jobs": jobs_count,
        "delay_seconds": delay_seconds,
        "fail_every": fail_every,
        "repeats": repeats,
        "queue_limit_threads": queue_limit,
        "results": rows,
        "note": (
            "Этот тест не измеряет CPU-вычисления "
            "или реальную сетевую производительность."
        ),
    }


def render_markdown(report: dict) -> str:
    """Формирование и сохранение результатов анализа."""

    lines = [
        "# Лабораторная работа № 3 — Последовательное и многопоточное выполнение",
        "",
        f"Нагрузка: {report['jobs']} заданий; "
        f"задержка: {report['delay_seconds']} s ; "
        f"повторения: {report['repeats']}.",
        "",
        "| Режим | Среднее время (с) | Производительность (заданий/с) | Ошибки |",
        "|---|---:|---:|---:|",
    ]

    for row in report["results"]:
        lines.append(
            f"| {row['mode']} | "
            f"{row['wall_mean_seconds']:.3f} | "
            f"{row['throughput_mean_jobs_per_second']:.2f} | "
            f"{row['runs'][0]['failed']} |"
        )

    lines += [
        "",
        "В обоих режимах используется одинаковая синтетическая нагрузка.",
        "Время включает операции SQLite.",
        "Проверено ограничение конкурентного выполнения.",
        "Ошибки моделируются детерминированно.",
        "CPU-нагрузка изучается отдельно.",
    ]

    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()

    parser.add_argument("--jobs", type=int, default=30)
    parser.add_argument("--delay", type=float, default=0.05)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--queue", type=int, default=5)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--fail-every", type=int, default=10)

    parser.add_argument(
        "--output",
        type=Path,
        default=Path(
            "data/lab3/load_benchmark.json"
        ),
    )

    args = parser.parse_args()

    report = benchmark_delayed(
        jobs_count=args.jobs,
        delay_seconds=args.delay,
        concurrent_workers=args.workers,
        queue_limit=args.queue,
        repeats=args.repeats,
        fail_every=args.fail_every,
    )

    args.output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    args.output.write_text(
        json.dumps(
            report,
            indent=2,
            ensure_ascii=False,
        ) + "\n",
        encoding="utf-8",
    )

    markdown_path = args.output.with_suffix(".md")

    markdown_path.write_text(
        render_markdown(report),
        encoding="utf-8",
    )

    print(
        "Отчёты сохранены:",
        args.output,
        "et",
        markdown_path,
    )


if __name__ == "__main__":
    main()
