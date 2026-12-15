import json
from collections.abc import Iterator
from pathlib import Path

from .models import Submission
from .parser import SubmissionSchemaError, parse_submission
from .validation import validate_submission


def iter_jsonl_lines(path: str | Path) -> Iterator[tuple[int, str]]:
    """Пояснение к реализации компонента."""

    with open(path, "r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            if line.strip():
                yield line_number, line


def iter_jsonl_records(path: str | Path) -> Iterator[tuple[int, object]]:
    """Пояснение к реализации компонента."""

    for line_number, line in iter_jsonl_lines(path):
        data = json.loads(line)
        yield line_number, data

def iter_jsonl_results(
    path: str | Path,
) -> Iterator[tuple[int, dict[str, object] | None, str | None]]:
    """Проверка ошибок и обработка исключений."""

    for line_number, line in iter_jsonl_lines(path):
        try:
            data = json.loads(line)

        except json.JSONDecodeError as error:
            yield line_number, None, f"Некорректный JSON: {error.msg}"
            continue

        if not isinstance(data, dict):
            yield line_number, None, "Строка должна содержать объект JSON."
            continue

        yield line_number, data, None

def iter_jsonl_results(
    path: str | Path,
) -> Iterator[tuple[int, dict[str, object] | None, str | None]]:
    """Проверка ошибок и обработка исключений."""

    for line_number, line in iter_jsonl_lines(path):
        try:
            data = json.loads(line)

        except json.JSONDecodeError as error:
            yield line_number, None, f"Некорректный JSON: {error.msg}"
            continue

        if not isinstance(data, dict):
            yield line_number, None, "Строка должна содержать объект JSON."
            continue

        yield line_number, data, None

def iter_validated_submissions(
    path: str | Path,
) -> Iterator[tuple[int, Submission | None, str | None]]:
    """Обработка и анализ учебных работ."""

    for line_number, data, json_error in iter_jsonl_results(path):

        if json_error is not None:
            yield line_number, None, json_error
            continue

        try:
            submission = parse_submission(data)

            errors = validate_submission(submission)

            if errors:
                message = "; ".join(
                    f"{error.field}: {error.message}"
                    for error in errors
                )
                yield line_number, None, message
                continue

            yield line_number, submission, None

        except SubmissionSchemaError as error:
            yield line_number, None, (
                f"{error.field}: {error}"
            )

        except (TypeError, ValueError, AttributeError) as error:
            yield line_number, None, str(error)