
"""Управление заданиями и ограничением конкурентного выполнения."""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import time

from concurrent.futures import (
    ProcessPoolExecutor,
    ThreadPoolExecutor,
)
from pathlib import Path


def cpu_task(task: tuple[int, int]) -> int:
    """Пояснение к реализации компонента."""
    index, iterations = task
    value = (index + 1) * 2654435761 & 0xFFFFFFFF

    for step in range(iterations):
        value = (
            1664525 * value + 1013904223 + step
        ) & 0xFFFFFFFF
        value ^= value >> 13

    return value


def run_cpu_mode(
    mode: str,
    tasks: list[tuple[int, int]],
    workers: int,
) -> dict:

    if mode not in {"sequential", "threads", "processes"}:
        raise ValueError(f"Неизвестный режим: {mode}")

    if workers < 1 or not tasks:
        raise ValueError("Некорректные параметры")

    started = time.perf_counter()

    if mode == "sequential":
        results = [cpu_task(task) for task in tasks]

    else:
        executor_type = (
            ThreadPoolExecutor
            if mode == "threads"
            else ProcessPoolExecutor
        )

        with executor_type(max_workers=workers) as executor:
            results = list(executor.map(cpu_task, tasks))

    elapsed = time.perf_counter() - started

    checksum = hashlib.sha256(
        json.dumps(
            results,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()

    return {
        "mode": mode,
        "workers": 1 if mode == "sequential" else workers,
        "wall_seconds": elapsed,
        "throughput_tasks_per_second": len(tasks) / elapsed,
        "tasks_completed": len(results),
        "checksum": checksum,
    }


def benchmark_cpu(
    *,
    task_count: int = 16,
    iterations: int = 250_000,
    workers: int = 3,
    repeats: int = 2,
) -> dict:

    if min(task_count, iterations, workers, repeats) < 1:
        raise ValueError(
            "Все параметры должны быть >= 1"
        )

    tasks = [
        (index, iterations)
        for index in range(task_count)
    ]

    modes = ("sequential", "threads", "processes")
    summary = []
    reference_checksum = None

    for mode in modes:
        runs = []

        for trial in range(1, repeats + 1):
            result = run_cpu_mode(
                mode, tasks, workers
            )

            if reference_checksum is None:
                reference_checksum = result["checksum"]

            if result["checksum"] != reference_checksum:
                raise AssertionError(
                    "Результаты отличаются между режимами"
                )

            print(
                f"{mode:11s} запуск={trial}/{repeats} "
                f"время={result['wall_seconds']:.3f}s "
                f"производительность="
                f"{result['throughput_tasks_per_second']:.2f} "
                f"заданий/с",
                flush=True,
            )

            runs.append(result)

        summary.append({
            "mode": mode,
            "workers": runs[0]["workers"],
            "mean_wall_seconds": statistics.mean(
                item["wall_seconds"] for item in runs
            ),
            "median_wall_seconds": statistics.median(
                item["wall_seconds"] for item in runs
            ),
            "mean_throughput": statistics.mean(
                item["throughput_tasks_per_second"]
                for item in runs
            ),
            "runs": runs,
        })

    baseline = summary[0]["median_wall_seconds"]

    for row in summary:
        row["speedup_vs_sequential"] = (
            baseline / row["median_wall_seconds"]
        )

    return {
        "workload": (
            "Детерминированные вычисления Python без I/O"
        ),
        "task_count": task_count,
        "iterations_per_task": iterations,
        "workers": workers,
        "repeats": repeats,
        "checksum": reference_checksum,
        "results": summary,
        "caveat": (
            "Время запуска процессов включено; "
            "результаты зависят от системы."
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="CPU benchmark — лабораторная работа № 3"
    )

    parser.add_argument(
        "--tasks", type=int, default=16
    )
    parser.add_argument(
        "--iterations", type=int, default=250_000
    )
    parser.add_argument(
        "--workers", type=int, default=3
    )
    parser.add_argument(
        "--repeats", type=int, default=2
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/lab3/cpu_benchmark.json"),
    )

    args = parser.parse_args()

    result = benchmark_cpu(
        task_count=args.tasks,
        iterations=args.iterations,
        workers=args.workers,
        repeats=args.repeats,
    )

    args.output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    args.output.write_text(
        json.dumps(
            result,
            ensure_ascii=False,
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )

    print("Результаты сохранены:", args.output)
    print(
        "Контрольная сумма одинакова во всех трёх режимах:",
        result["checksum"],
    )


if __name__ == "__main__":
    main()
