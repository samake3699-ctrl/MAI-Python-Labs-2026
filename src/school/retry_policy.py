
from dataclasses import dataclass

from .failures import TransientAnalysisError


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 3
    base_delay: float = 0.2
    max_delay: float = 2.0
    jitter_ratio: float = 0.2

    def __post_init__(self):
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")

        if self.base_delay <= 0:
            raise ValueError("base_delay must be positive")

        if self.max_delay < self.base_delay:
            raise ValueError("max_delay must be >= base_delay")

        if not 0 <= self.jitter_ratio <= 1:
            raise ValueError("Invalid jitter_ratio")

    def should_retry(
        self,
        error: Exception,
        attempt_no: int
    ) -> bool:
        if attempt_no < 1:
            raise ValueError("Invalid attempt number")

        return (
            isinstance(error, TransientAnalysisError)
            and attempt_no < self.max_attempts
        )

    def delay_seconds(
        self,
        failed_attempt: int,
        random_value: float
    ) -> float:
        if not 1 <= failed_attempt < self.max_attempts:
            raise ValueError("No retry available")

        if not 0 <= random_value <= 1:
            raise ValueError("random_value must be 0..1")

        backoff = min(
            self.base_delay * (2 ** (failed_attempt - 1)),
            self.max_delay
        )

        factor = 1 + self.jitter_ratio * (
            2 * random_value - 1
        )

        return min(self.max_delay, backoff * factor)
