"""Сравнение программ с использованием признаков кода."""
from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

from .candidates import iter_candidates
from .corpus import TEMPLATE
from .streaming import iter_jsonl_results, iter_validated_submissions

Method = Literal["token", "ast"]
TEMPLATES = {"template-001": TEMPLATE}


@dataclass(frozen=True)
class ScoredPair:
    pair_id: str
    left_id: str
    right_id: str
    split: str
    derivation_relation: bool
    template_only: bool
    token_score: float | None
    ast_score: float | None
    evidence: dict[str, object] | None
    warning: str | None


def _jsonl_objects(path: Path) -> list[dict[str, object]]:
    """Пояснение к реализации компонента."""
    records: list[dict[str, object]] = []
    for line_number, record, error in iter_jsonl_results(path):
        if error is not None or record is None:
            raise ValueError(f"{path.name}, строка {line_number}: {error}")
        records.append(record)
    return records


def load_scored_pairs(
    directory: str | Path,
    templates: dict[str, str] | None = None,
) -> list[ScoredPair]:
    directory = Path(directory)
    active_templates = TEMPLATES if templates is None else templates
    submissions = {}
    for line_number, submission, error in iter_validated_submissions(
        directory / "submissions.jsonl"
    ):
        if error is not None or submission is None:
            raise ValueError(f"submissions.jsonl, строка {line_number}: {error}")
        if submission.submission_id in submissions:
            raise ValueError(f"Повторная работа: {submission.submission_id}")
        submissions[submission.submission_id] = submission

    provenance: dict[str, dict[str, object]] = {}
    split_families: dict[str, set[str]] = {"tuning": set(), "evaluation": set()}
    for record in _jsonl_objects(directory / "provenance.jsonl"):
        submission_id = record.get("submission_id")
        split = record.get("split")
        family = record.get("family_id")
        if not isinstance(submission_id, str) or submission_id not in submissions:
            raise ValueError(f"Неизвестные сведения о происхождении: {submission_id}")
        if submission_id in provenance:
            raise ValueError(f"Повторные сведения о происхождении: {submission_id}")
        if split not in split_families or not isinstance(family, str) or not family:
            raise ValueError(f"Некорректное происхождение для {submission_id}")
        provenance[submission_id] = record
        split_families[split].add(family)

    if len(provenance) != len(submissions):
        raise ValueError("У некоторых работ отсутствуют сведения о происхождении")
    if split_families["tuning"] & split_families["evaluation"]:
        raise ValueError("Пересечение семейств между tuning и evaluation")

    pairs: list[ScoredPair] = []
    seen_pairs: set[str] = set()
    for record in _jsonl_objects(directory / "pairs.jsonl"):
        pair_id = record.get("pair_id")
        left_id = record.get("left_id")
        right_id = record.get("right_id")
        split = record.get("split")
        label = record.get("derivation_relation")
        template_only = record.get("template_only")
        if not isinstance(pair_id, str) or pair_id in seen_pairs:
            raise ValueError(f"Идентификатор пары отсутствует или повторяется: {pair_id}")
        seen_pairs.add(pair_id)
        if left_id not in submissions or right_id not in submissions:
            raise ValueError(f"Неизвестная работа в {pair_id}")
        if split not in split_families:
            raise ValueError(f"Неизвестная выборка в {pair_id}")
        if type(label) is not bool or type(template_only) is not bool:
            raise ValueError(f"Некорректные метки для {pair_id}")
        left = submissions[left_id]
        right = submissions[right_id]
        if left.submission_id == right.submission_id or left.student_id == right.student_id:
            raise ValueError(f"Совпадение работы или одного студента: {pair_id}")
        if left.assignment_id != right.assignment_id:
            raise ValueError(f"Разные задания: {pair_id}")
        if provenance[left_id]["split"] != split or provenance[right_id]["split"] != split:
            raise ValueError(f"Пара пересекает выборки: {pair_id}")
        if (
            provenance[left_id]["family_id"] != record.get("left_family_id")
            or provenance[right_id]["family_id"] != record.get("right_family_id")
        ):
            raise ValueError(f"Несогласованное семейство: {pair_id}")

        candidate = next(iter(iter_candidates(left, [right], active_templates)))
        pairs.append(
            ScoredPair(
                pair_id=pair_id,
                left_id=left_id,
                right_id=right_id,
                split=split,
                derivation_relation=label,
                template_only=template_only,
                token_score=candidate.token_score,
                ast_score=candidate.ast_score,
                evidence=asdict(candidate.evidence) if candidate.evidence else None,
                warning=candidate.warning,
            )
        )
    return pairs


def get_score(pair: ScoredPair, method: Method) -> float | None:
    """Измерение и сравнение производительности."""
    if method == "token":
        return pair.token_score
    if method == "ast":
        return pair.ast_score
    raise ValueError(f"Неизвестный метод: {method}")


def confusion_metrics(
    pairs: list[ScoredPair], method: Method, threshold: float
) -> dict[str, int | float | list[list[int]]]:
    """Пояснение к реализации компонента."""
    if not 0.0 <= threshold <= 1.0:
        raise ValueError("Порог должен находиться в интервале от 0 до 1")
    tp = fp = tn = fn = undefined = 0
    for pair in pairs:
        score = get_score(pair, method)
        if score is None:
            undefined += 1
            continue
        review_required = score >= threshold
        if review_required and pair.derivation_relation:
            tp += 1
        elif review_required and not pair.derivation_relation:
            fp += 1
        elif not review_required and pair.derivation_relation:
            fn += 1
        else:
            tn += 1

    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "total_pairs": len(pairs),
        "scored_pairs": len(pairs) - undefined,
        "undefined": undefined,
        "undefined_fraction": undefined / len(pairs) if pairs else 0.0,
        "threshold": threshold,
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "confusion_matrix": [[tn, fp], [fn, tp]],
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }


def choose_threshold(tuning_pairs: list[ScoredPair], method: Method) -> float:
    """Проверка параметров и конфигурации."""
    values = [get_score(pair, method) for pair in tuning_pairs]
    scores = [score for score in values if score is not None]
    if not scores:
        raise ValueError(f"Нет оценок для настройки метода {method}")
    candidates = sorted(set(scores) | {0.0, 1.0})
    return max(
        candidates,
        key=lambda threshold: (
            confusion_metrics(tuning_pairs, method, threshold)["f1"],
            threshold,
        ),
    )


def build_report(
    directory: str | Path,
    templates: dict[str, str] | None = None,
) -> dict[str, object]:
    pairs = load_scored_pairs(directory, templates=templates)
    tuning = [pair for pair in pairs if pair.split == "tuning"]
    evaluation = [pair for pair in pairs if pair.split == "evaluation"]
    if not tuning or not evaluation:
        raise ValueError("Выборки tuning и evaluation не должны быть пустыми")

    methods: dict[str, dict[str, object]] = {}
    for method in ("token", "ast"):
        threshold = choose_threshold(tuning, method)
        methods[method] = {
            "threshold_from_tuning": threshold,
            "tuning": confusion_metrics(tuning, method, threshold),
            "evaluation": confusion_metrics(evaluation, method, threshold),
        }

    evaluated_pairs = []
    for pair in evaluation:
        record = asdict(pair)
        record["review_required"] = {
            method: (
                None if get_score(pair, method) is None
                else get_score(pair, method) >= methods[method]["threshold_from_tuning"]
            )
            for method in ("token", "ast")
        }
        evaluated_pairs.append(record)

    return {
        "schema_version": 1,
        "corpus": "учебный синтетический корпус: результаты не обобщаются на реальные работы студентов",
        "task": "выявлять потенциальную производность для ручной проверки, а не доказывать нарушение",
        "threshold_rule": "максимизировать F1 на tuning; при равенстве выбрать наибольший порог",
        "evaluation_rule": "порог зафиксирован до оценки; метрики рассчитаны для определённых оценок",
        "n_pairs": len(pairs),
        "n_tuning": len(tuning),
        "n_evaluation": len(evaluation),
        "methods": methods,
        "evaluated_pairs": evaluated_pairs,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Оценка сходства — лабораторная работа № 2")
    parser.add_argument("--data", type=Path, default=Path("data/lab2"))
    parser.add_argument("--output", type=Path, default=Path("data/lab2/evaluation_report.json"))
    args = parser.parse_args()
    report = build_report(args.data)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Отчёт сохранён: {args.output}")
    print(f"Пар: {report['n_pairs']} ; tuning : {report['n_tuning']} ; оценка: {report['n_evaluation']}")
    for method, result in report["methods"].items():
        summary = result["evaluation"]
        print(
            f"{method.upper()} | порог={result['threshold_from_tuning']:.4f} "
            f"| precision={summary['precision']:.3f} "
            f"| recall={summary['recall']:.3f} "
            f"| F1={summary['f1']:.3f} "
            f"| неопределено={summary['undefined']}/{summary['total_pairs']}"
        )


if __name__ == "__main__":
    main()
