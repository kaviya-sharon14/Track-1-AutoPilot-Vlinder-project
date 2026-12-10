"""Retry helper with exponential backoff for external API calls."""

import time
from typing import Callable, TypeVar

T = TypeVar("T")


class RetryExhaustedError(RuntimeError):
    """Raised when an API call fails after all retry attempts."""


def retry_with_backoff(
    fn: Callable[[], T],
    max_attempts: int = 3,
    base_delay: float = 0.5,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> T:
    """Retry fn up to max_attempts times with exponential backoff."""
    last_exc: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            return fn()
        except Exception as exc:
            last_exc = exc
            if attempt < max_attempts:
                sleep_fn(base_delay * (2 ** (attempt - 1)))
    raise RetryExhaustedError(f"Failed after {max_attempts} attempts: {last_exc}") from last_exc
