"""The usual way: so many requests at a time, each taking so long, gives so many a second."""

from __future__ import annotations

from collections.abc import Sequence
from statistics import fmean


def capacity_from_latency(latencies: Sequence[float], at_a_time: int) -> float:
    """Requests a second if ``at_a_time`` of them run side by side with this mean latency."""
    return at_a_time / fmean(latencies)
