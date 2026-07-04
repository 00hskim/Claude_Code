"""Error categorization + retry policy.

Maps to Claude Code's services/api/errors.ts + withRetry.ts.
Simplified: just exponential backoff for transient errors.
"""
from __future__ import annotations
import time
from typing import Any, Callable, TypeVar


T = TypeVar("T")


def is_retryable(exc: BaseException) -> bool:
    """Heuristic: transient API errors are retryable."""
    msg = str(exc).lower()
    # Network / timeout / overload
    keywords = (
        "timeout", "timed out", "connection",
        "overloaded", "rate limit", "429", "503", "502", "504", "529",
        "temporarily", "retry",
    )
    return any(k in msg for k in keywords)


def is_auth_error(exc: BaseException) -> bool:
    msg = str(exc).lower()
    return any(k in msg for k in ("401", "403", "unauthorized", "permission denied", "invalid api key"))


def call_with_retry(
    fn: Callable[[], T],
    *,
    max_retries: int = 3,
    base_delay: float = 2.0,
) -> T:
    """Run fn() with exponential backoff on retryable errors."""
    last_exc: BaseException | None = None
    for attempt in range(max_retries + 1):
        try:
            return fn()
        except BaseException as e:
            last_exc = e
            if is_auth_error(e):
                raise
            if not is_retryable(e) or attempt == max_retries:
                raise
            wait = base_delay * (2 ** attempt)
            time.sleep(wait)
    assert last_exc is not None
    raise last_exc
