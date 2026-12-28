"""Say how sure a ratio is, for costs that were measured in pairs.

"3 % faster" from twenty noisy pairs can mean anything between 8 % faster and 2 % slower. Drawing
the pairs again with replacement, many times, shows how much the ratio depends on which pairs there
happened to be. Pairs stay together, so whatever slowed both runs of a pair does not matter.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from dataclasses import dataclass
from statistics import fmean

MIN_PAIRS = 5


@dataclass(frozen=True)
class RatioInterval:
    """``ratio`` is candidate over reference; ``low`` and ``high`` enclose the true one."""

    ratio: float
    low: float
    high: float
    pairs: int
    confidence: float

    @property
    def clear(self) -> bool:
        """Whether "no difference" lies outside of the interval."""
        return self.low > 1 or self.high < 1


def _checked(reference: Sequence[float], candidate: Sequence[float]) -> None:
    if len(reference) != len(candidate):
        raise ValueError(f"{len(reference)} and {len(candidate)} costs do not make pairs")


def paired_bootstrap(
    reference: Sequence[float],
    candidate: Sequence[float],
    *,
    confidence: float = 0.95,
    resamples: int = 2000,
    seed: int = 0,
) -> RatioInterval:
    """The geometric mean of the pairs' ratios and an interval around it.

    ``reference[i]`` and ``candidate[i]`` are the costs of one pair, measured next to each other.
    The same ``seed`` gives the same interval.
    """
    _checked(reference, candidate)
    if len(reference) < MIN_PAIRS:
        raise ValueError(f"at least {MIN_PAIRS} pairs are needed")
    if min(min(reference), min(candidate)) <= 0:
        raise ValueError("costs must be positive")
    if not 0 < confidence < 1 or resamples < 100:
        raise ValueError("confidence must be between 0 and 1, resamples at least 100")
    logs = [math.log(b / a) for a, b in zip(reference, candidate, strict=True)]
    pick, count = random.Random(seed), len(logs)
    means = sorted(fmean(pick.choices(logs, k=count)) for _ in range(resamples))
    outside = int((1 - confidence) / 2 * resamples)
    return RatioInterval(
        ratio=math.exp(fmean(logs)),
        low=math.exp(means[outside]),
        high=math.exp(means[-1 - outside]),
        pairs=count,
        confidence=confidence,
    )


def sign_test(reference: Sequence[float], candidate: Sequence[float]) -> float:
    """How likely pairs would point one way at least this often if there were no difference.

    Exact and two-sided; it asks nothing of the size of the costs. Equal pairs are left out.
    """
    _checked(reference, candidate)
    lower = sum(b < a for a, b in zip(reference, candidate, strict=True))
    higher = sum(b > a for a, b in zip(reference, candidate, strict=True))
    pairs = lower + higher
    ways = tail = 1  # of getting no win at all; then one win, two wins, ...
    for wins in range(1, min(lower, higher) + 1):
        ways = ways * (pairs - wins + 1) // wins
        tail += ways
    return min(1.0, 2 * tail / 2**pairs)
