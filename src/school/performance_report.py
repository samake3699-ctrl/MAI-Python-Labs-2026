
"""Формирование и сохранение результатов анализа."""

import json
import pstats
from pathlib import Path


def calculate_gain(before: float, after: float) -> float:
    """Пояснение к реализации компонента."""

    if before <= 0 or after < 0:
        raise ValueError("Некорректные длительности")

    return (before - after) / before * 100


def build_markdown(
    baseline: dict,
    optimized: dict,
    profile_path: Path | None = None,
) -> str:
    """Формирование и сохранение результатов анализа."""

    before_rows = {
        row["size"]: row
        for row in baseline["results"]
    }

    after_rows = {
        row["size"]: row
        for row in optimized["results"]
    }

    if before_rows.keys() != after_rows.keys():
        raise ValueError(
            "Размеры экспериментальных выборок не совпадают"
        )

    lines = [
        "# Лабораторная работа № 2 — Отчёт о производительности",
        "",
        "## Сравнение до и после оптимизации",
        "",
        "| Записей | До (с) | После (с) | Сокращение времени (%) |",
        "|---:|---:|---:|---:|",
    ]

    for size in sorted(before_rows):
        before = before_rows[size]["wall_mean_seconds"]
        after = after_rows[size]["wall_mean_seconds"]

        gain = calculate_gain(before, after)

        lines.append(
            f"| {size} | {before:.3f} | "
            f"{after:.3f} | {gain:.1f} |"
        )

    lines.extend([
        "",
        "## Методика измерений",
        "",
        "- Для каждого размера выполнено три повторения.",
        "- Измерения выполнены для 100, 1000 и 5000 записей.",
        "- Использованы воспроизводимые синтетические данные.",
        "- Сравнение проводилось с фиксированным эталоном.",
        "- Применялось потоковое чтение JSONL.",
        "- Время измерялось с помощью time.perf_counter().",
        "- Выделение памяти Python отслеживалось с помощью tracemalloc.",
        "- Генерация данных не включалась во время измерения.",
        "",
        "## Оптимизация",
        "",
        "Признаки Token и AST эталона "
        "вычисляются один раз за запуск.",
        "",
        "## Анализ cProfile",
        "",
    ])

    if profile_path is not None and profile_path.exists():
        stats = pstats.Stats(str(profile_path)).stats

        targets = (
            "extract_ast_features",
            "dump",
            "extract_code_tokens",
        )

        for target in targets:
            matches = [
                (key, values)
                for key, values in stats.items()
                if key[2] == target
            ]

            if not matches:
                continue

            key, values = max(
                matches,
                key=lambda item: item[1][3],
            )

            calls = values[1]
            cumulative = values[3]

            lines.append(
                f"- `{key[2]}` : {calls} appels, "
                f"{cumulative:.3f} с накопленного времени."
            )

    else:
        lines.append(
            "Файл профилирования отсутствует."
        )

    lines.extend([
        "",
        "## Ограничения",
        "",
        "- Набор данных является синтетическим.",
        "- Измерения не охватывают все пары.",
        "- tracemalloc не измеряет всю оперативную память Windows.",
        "- Накопленное время cProfile может пересекаться.",
        "- Высокое сходство не доказывает плагиат.",
        "",
    ])

    return "\n".join(lines)


def main() -> None:
    directory = Path("data/lab2")

    baseline = json.loads(
        (directory / "performance_baseline.json")
        .read_text(encoding="utf-8")
    )

    optimized = json.loads(
        (directory / "performance_optimized.json")
        .read_text(encoding="utf-8")
    )

    markdown = build_markdown(
        baseline,
        optimized,
        directory / "profile_optimized_1000.prof",
    )

    output = directory / "performance_report.md"

    output.write_text(markdown, encoding="utf-8")

    print(f"Отчёт сохранён: {output}")
    print(markdown)


if __name__ == "__main__":
    main()
