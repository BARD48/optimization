"""The usual way: collect all values in a list, then calculate from the list."""

from __future__ import annotations

import math
import statistics
from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class Summary:
    count: int
    mean: float | None
    variance: float | None
    minimum: float | None
    maximum: float | None
    top: list[float]


def summarise(values: Iterable[float], top: int = 0, *, exact: bool = True) -> Summary:
    """``exact`` takes the variance from ``statistics``, which calculates with fractions.

    Otherwise it is a sum of squared distances in floating point: as good for most purposes, and
    much quicker.
    """
    held = list(values)
    if not held:
        return Summary(0, None, None, None, None, [])
    mean, variance = statistics.fmean(held), None
    if len(held) > 1 and exact:
        variance = statistics.variance(held)
    elif len(held) > 1:
        variance = math.fsum((value - mean) ** 2 for value in held) / (len(held) - 1)
    largest = sorted(held, reverse=True)[:top]
    return Summary(len(held), mean, variance, min(held), max(held), largest)
