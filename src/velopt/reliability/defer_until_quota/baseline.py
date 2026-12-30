"""The usual way: try, fail, retry, and give the job up."""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

from velopt.reliability.defer_until_quota.optimized import QuotaExhausted

T = TypeVar("T")


def run_with_retries(step: Callable[[], T], *, attempts: int = 3) -> T:
    """Every attempt prepares the whole work again; the last refusal is raised."""
    for attempt in range(1, attempts + 1):
        try:
            return step()
        except QuotaExhausted:
            if attempt == attempts:
                raise
    raise ValueError("attempts must be at least 1")
