"""The usual way: the smallest limit under which nothing was killed."""

from __future__ import annotations

from collections.abc import Iterable

from velopt.measurement.limit_knee.optimized import LimitSample


def smallest_that_survived(samples: Iterable[LimitSample]) -> int | None:
    """The smallest limit with finished operations in every run."""
    done: dict[int, bool] = {}
    for sample in samples:
        done[sample.limit] = done.get(sample.limit, True) and sample.operations > 0
    return min((limit for limit, alive in done.items() if alive), default=None)
