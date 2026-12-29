"""The usual way: the number of jobs divided by the time the run took."""

from __future__ import annotations

from collections.abc import Sequence


def total_rate(finished: Sequence[float], started: float) -> float:
    """Jobs for each unit of time, from the start of the consumer to the last completion."""
    return len(finished) / (max(finished) - started)
