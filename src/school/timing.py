"""Lab 1 - decorateur type, avec preservation des metadonnees."""

from __future__ import annotations

from functools import wraps
from time import perf_counter
from typing import Callable, ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")


def measure_time(
    recorder: Callable[[str, float], None],
) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Mesurer une fonction sans changer son interface ou son resultat."""

    def decorate(function: Callable[P, R]) -> Callable[P, R]:
        @wraps(function)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            start = perf_counter()
            try:
                return function(*args, **kwargs)
            finally:
                recorder(function.__name__, (perf_counter() - start) * 1000)
        return wrapper

    return decorate
