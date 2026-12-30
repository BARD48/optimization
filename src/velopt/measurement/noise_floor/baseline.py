"""The usual way: run both, compare the means, and report what differs by more than a hair."""

from __future__ import annotations

import statistics
from collections.abc import Callable


def compare(
    reference: Callable[[], float],
    candidate: Callable[[], float],
    *,
    runs: int = 20,
    worth_reporting: float = 0.01,
) -> tuple[float, str]:
    """The ratio of the means, and ``lower``, ``higher`` or ``no difference``."""
    first = statistics.fmean(reference() for _ in range(runs))
    ratio = statistics.fmean(candidate() for _ in range(runs)) / first
    if abs(ratio - 1) <= worth_reporting:
        return ratio, "no difference"
    return ratio, "lower" if ratio < 1 else "higher"
