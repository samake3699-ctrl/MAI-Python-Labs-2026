
import random
import time

from collections.abc import Callable
from typing import TypeVar

from .retry_policy import RetryPolicy


T = TypeVar("T")


def execute_with_retry(
    operation: Callable[[], T],
    policy: RetryPolicy,
    *,
    sleep_fn: Callable[[float], None] = time.sleep,
    random_fn: Callable[[], float] = random.random,
) -> T:
    """Execute une operation avec des tentatives limitees."""

    for attempt_no in range(1, policy.max_attempts + 1):
        try:
            return operation()

        except Exception as error:
            if not policy.should_retry(error, attempt_no):
                raise

            delay = policy.delay_seconds(
                attempt_no,
                random_fn()
            )

            sleep_fn(delay)

    raise RuntimeError("Unexpected retry state")
