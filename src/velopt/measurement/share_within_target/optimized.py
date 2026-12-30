"""Judge a service by all of its requests, not by those that came back.

A percentile over successful requests improves when slow requests start to fail: they leave the
list. The share of all requests that finished within a target cannot be improved that way, because
a request that failed or never ended stays in the denominator and counts as not finished.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from statistics import NormalDist


@dataclass(frozen=True)
class TargetShare:
    """``within`` of ``total`` requests finished within ``target`` seconds."""

    target: float
    within: int
    total: int
    failed: int  #: of the others, how many have no time at all
    low: float  #: the interval that encloses the true share with the given confidence
    high: float

    @property
    def share(self) -> float:
        return self.within / self.total

    def meets(self, goal: float) -> bool | None:
        """Whether the true share is at least ``goal``; ``None`` if these requests cannot tell."""
        if self.low >= goal:
            return True
        return False if self.high < goal else None


def share_within(
    seconds: Iterable[float | None], target: float, *, confidence: float = 0.95
) -> TargetShare | None:
    """The share of **all** requests that finished in at most ``target`` seconds.

    ``seconds`` has one entry for each request that was sent: its duration, or ``None`` if it
    failed, was refused or never ended. Without any request there is no share, and the result is
    ``None``. Choose ``target`` before you look at the figures; one that is chosen afterwards can
    prove anything.

    The interval is Wilson's. It stays between 0 and 1 and also holds for few requests and for
    shares near 0 or 1. It takes the requests as independent.

    Raises ``ValueError`` for a target that is not above 0, a confidence outside 0 to 1, and a
    duration that is negative or not a number.
    """
    if not 0 < target < math.inf:
        raise ValueError("target must be a number above 0")
    if not 0 < confidence < 1:
        raise ValueError("confidence must be between 0 and 1")
    within = total = failed = 0
    for value in seconds:
        total += 1
        if value is None or value == math.inf:
            failed += 1
        elif not value >= 0:
            raise ValueError(f"a duration cannot be {value!r}; use None for a failed request")
        elif value <= target:
            within += 1
    if not total:
        return None
    low, high = _wilson(within, total, NormalDist().inv_cdf((1 + confidence) / 2))
    return TargetShare(target, within, total, failed, low, high)


def _wilson(hits: int, total: int, z: float) -> tuple[float, float]:
    """The shares whose expected spread, z standard deviations wide, still reaches ``hits``."""
    middle = hits + z * z / 2
    reach = z * math.sqrt(hits * (total - hits) / total + z * z / 4)
    size = total + z * z
    # At the ends the formula gives exactly 0 and 1, but for the last bit.
    low = 0.0 if hits == 0 else (middle - reach) / size
    return low, 1.0 if hits == total else (middle + reach) / size
