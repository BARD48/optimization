"""The usual ways: average the percentiles of the replicas, or send all values to one place."""

from __future__ import annotations

import math
import statistics
from collections.abc import Sequence


def percentile(values: Sequence[float], share: float) -> float:
    """The exact nearest-rank percentile; every value has to be kept and sorted."""
    ordered = sorted(values)
    return ordered[max(1, math.ceil(share * len(ordered) - 1e-9)) - 1]


def mean_of_percentiles(replicas: Sequence[Sequence[float]], share: float) -> float:
    """Each replica reports its own percentile, and a dashboard draws the mean of them."""
    return statistics.fmean(percentile(values, share) for values in replicas)


def pooled_percentile(replicas: Sequence[Sequence[float]], share: float) -> float:
    """The right answer, at the price of moving and sorting every single value."""
    return percentile([value for values in replicas for value in values], share)
