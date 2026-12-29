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
EXACT_PAIRS = 16  # up to here every way of flipping the signs is tried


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


def sign_flip_test(
    reference: Sequence[float],
    candidate: Sequence[float],
    *,
    rounds: int = 10_000,
    seed: int = 0,
) -> float:
    """How likely the mean paired difference would be this far from zero if there were no effect.

    Without an effect, ``candidate[i] - reference[i]`` is as likely as its negative. The test
    flips the signs of the differences and counts how often the mean is at least as far from zero
    as the one observed (two-sided). It uses the size of the differences and assumes no shape, only
    that symmetry. Up to ``EXACT_PAIRS`` differences that are not zero, all ways are counted and the
    result is exact; ``rounds`` and ``seed`` then have no effect. Beyond, ``rounds`` random ways are
    drawn and the result is ``(hits + 1) / (rounds + 1)``, which is never zero. For ratios, pass
    the logarithms of the costs. 1.0 if every pair is equal.
    """
    _checked(reference, candidate)
    if len(reference) < MIN_PAIRS:
        raise ValueError(f"at least {MIN_PAIRS} pairs are needed")
    if rounds < 100:
        raise ValueError("rounds must be at least 100")
    differences = [b - a for a, b in zip(reference, candidate, strict=True)]
    if not all(map(math.isfinite, differences)):
        raise ValueError("costs and their differences must be finite")
    # A zero stays zero whatever its sign: it cannot change the answer.
    differences = [d for d in differences if d != 0]
    if not differences:
        return 1.0
    total = math.fsum(differences)
    # Sums that are equal on paper may differ in the last digits; they count as ties.
    threshold = abs(total) - 1e-9 * math.fsum(map(abs, differences))
    count = len(differences)
    if count <= EXACT_PAIRS:
        sums = [0.0]
        for difference in differences:
            sums = [s + difference for s in sums] + [s - difference for s in sums]
        return sum(abs(s) >= threshold for s in sums) / len(sums)
    pick, hits = random.Random(seed), 0
    for _ in range(rounds):
        signs = pick.getrandbits(count)
        flipped = math.fsum(-d if signs >> i & 1 else d for i, d in enumerate(differences))
        hits += abs(flipped) >= threshold
    return (hits + 1) / (rounds + 1)
