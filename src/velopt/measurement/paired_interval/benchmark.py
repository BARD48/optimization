"""A bare ratio of means against an interval, on pairs whose true ratio is known."""

from __future__ import annotations

import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.paired_interval import baseline, optimized

TRUTH = 0.96

Pairs = tuple[list[float], list[float]]


@dataclass(frozen=True)
class Statement:
    ratio: float
    low: float
    high: float


def trial(truth: float, pairs: int, noise: float, seed: int) -> Pairs:
    """Costs in pairs. Each pair has a level of its own, as on a machine whose load changes."""
    pick = random.Random(f"{truth}/{pairs}/{noise}/{seed}")
    reference, candidate = [], []
    for _ in range(pairs):
        level = pick.lognormvariate(0, 0.3)
        reference.append(level * pick.lognormvariate(0, noise))
        candidate.append(level * truth * pick.lognormvariate(0, noise))
    return reference, candidate


def _data(trials: int) -> list[Pairs]:
    return [trial(TRUTH, 20, 0.05, seed) for seed in range(trials)]


def _bare(data: Sequence[Pairs]) -> list[Statement]:
    ratios = [baseline.ratio(*pairs) for pairs in data]
    return [Statement(ratio, ratio, ratio) for ratio in ratios]


def _interval(data: Sequence[Pairs]) -> list[Statement]:
    found = [optimized.paired_bootstrap(*pairs, resamples=1000) for pairs in data]
    return [Statement(interval.ratio, interval.low, interval.high) for interval in found]


def same_ratio(expected: list[Statement], result: list[Statement]) -> bool:
    """Both estimate the same ratio; the two kinds of mean differ a little on noisy pairs."""
    return len(expected) == len(result) and all(
        abs(a.ratio / b.ratio - 1) < 0.05 for a, b in zip(expected, result, strict=True)
    )


def _facts(statements: list[Statement]) -> Mapping[str, float]:
    right = sum(s.low <= TRUTH <= s.high for s in statements)
    return {"contains_truth": right, "of": len(statements)}


SUITE = Suite(
    technique="measurement.paired_interval",
    variants=(Variant("ratio of means", _bare), Variant("paired bootstrap", _interval)),
    datasets={"small": lambda: _data(4), "medium": lambda: _data(20), "large": lambda: _data(100)},
    equivalent=same_ratio,
    observe=_facts,
    time_is_secondary=True,
    notes="contains_truth: statements that include the true ratio; a bare number never does",
)
