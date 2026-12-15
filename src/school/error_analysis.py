
"""Проверка ошибок и обработка исключений."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .evaluation import (
    ScoredPair,
    build_report,
    get_score,
    load_scored_pairs,
)


def categorize(
    pair: ScoredPair,
    method: str,
    threshold: float,
) -> str:
    """Пояснение к реализации компонента."""

    if not 0 <= threshold <= 1:
        raise ValueError("Некорректный порог")

    score = get_score(pair, method)

    if score is None:
        return "indetermine"

    alerte = score >= threshold

    if alerte and pair.derivation_relation:
        return "true_positive"

    if alerte and not pair.derivation_relation:
        return "false_positive"

    if not alerte and pair.derivation_relation:
        return "false_negative"

    return "true_negative"


def explain_case(category: str, template_only: bool) -> str:
    """Проверка ошибок и обработка исключений."""

    if category == "false_positive" and template_only:
        return (
            "Оба решения используют разрешённый шаблон. "
            "Такое сходство не доказывает плагиат."
        )

    if category == "false_positive":
        return (
            "Два независимых решения могут иметь "
            "общие структурные элементы."
        )

    if category == "false_negative":
        return (
            "Сходство не обнаружено. "
            "Проверьте преобразования и порог."
        )

    return "Изучите имеющуюся информацию."


def analyze_errors(directory: str | Path) -> dict:
    """Проверка ошибок и обработка исключений."""

    report = build_report(directory)
    pairs = load_scored_pairs(directory)

    results = []
    summary = {}

    for method in ("token", "ast"):

        threshold = report["methods"][method][
            "threshold_from_tuning"
        ]

        summary[method] = {}

        for split in ("tuning", "evaluation"):

            counters = {
                "true_positive": 0,
                "true_negative": 0,
                "false_positive": 0,
                "false_negative": 0,
                "indetermine": 0,
            }

            for pair in pairs:

                if pair.split != split:
                    continue

                category = categorize(
                    pair, method, threshold
                )

                counters[category] += 1

                if category not in (
                    "false_positive",
                    "false_negative",
                ):
                    continue

                results.append({
                    "pair_id": pair.pair_id,
                    "method": method,
                    "split": split,
                    "category": category,
                    "score": get_score(pair, method),
                    "threshold": threshold,
                    "template_only": pair.template_only,
                    "left_id": pair.left_id,
                    "right_id": pair.right_id,
                    "evidence": pair.evidence,
                    "explanation": explain_case(
                        category,
                        pair.template_only,
                    ),
                })

            summary[method][split] = counters

    # Проверка ошибок и обработка исключений.
    results.sort(
        key=lambda item: (
            item["split"] != "evaluation",
            not item["template_only"],
            item["pair_id"],
        )
    )

    return {
        "schema_version": 1,
        "summary": summary,
        "errors": results,
        "case_studies": results[:4],
        "warning": (
            "Пороги выбраны на выборке tuning. "
            "Только выборка evaluation даёт "
            "независимую оценку. "
            "Сигналы сходства не доказывают плагиат."
        ),
    }


def render_markdown(analysis: dict) -> str:
    """Формирование и сохранение результатов анализа."""

    lines = [
        "# Лабораторная работа № 2 — Анализ ошибок",
        "",
        analysis["warning"],
        "",
        "## Сводка результатов классификации",
        "",
        "| Метод | Выборка | FP | FN |",
        "|---|---|---:|---:|",
    ]

    for method, splits in analysis["summary"].items():
        for split, counts in splits.items():
            lines.append(
                f"| {method} | {split} | "
                f"{counts['false_positive']} | "
                f"{counts['false_negative']} |"
            )

    lines.extend(["", "## Разбор примеров", ""])

    if not analysis["case_studies"]:
        lines.append("Ошибок не обнаружено.")

    for index, case in enumerate(
        analysis["case_studies"], start=1
    ):

        lines.extend([
            f"### Пример {index}: {case['pair_id']}",
            "",
            f"- Метод: {case['method']}",
            f"- Выборка: {case['split']}",
            f"- Ошибка: {case['category']}",
            f"- Оценка: {case['score']:.4f}",
            f"- Порог: {case['threshold']:.4f}",
            f"- Пояснение: {case['explanation']}",
        ])

        evidence = case["evidence"]

        if evidence:
            lines.append(
                "- Строки: "
                f"{evidence['left_start']}-"
                f"{evidence['left_end']} и "
                f"{evidence['right_start']}-"
                f"{evidence['right_end']}"
            )

        lines.append("")

    return "\n".join(lines)


def main() -> None:
    """Формирование и сохранение результатов анализа."""

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--data",
        type=Path,
        default=Path("data/lab2"),
    )

    args = parser.parse_args()

    analysis = analyze_errors(args.data)

    json_path = args.data / "error_analysis.json"
    md_path = args.data / "error_analysis.md"

    json_path.write_text(
        json.dumps(
            analysis,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    md_path.write_text(
        render_markdown(analysis),
        encoding="utf-8",
    )

    print("Отчёты сохранены:")
    print(json_path)
    print(md_path)

    for method, splits in analysis["summary"].items():
        for split, counts in splits.items():
            print(
                f"{method.upper()} / {split} : "
                f"FP={counts['false_positive']} "
                f"FN={counts['false_negative']}"
            )

    print(
        "Разбор примеров:",
        len(analysis["case_studies"]),
    )


if __name__ == "__main__":
    main()
