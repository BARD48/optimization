"""The usual way: a uniform sample of the whole, and its average."""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from statistics import NormalDist
from typing import TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class UniformRate:
    rate: float
    low: float
    high: float
    measured: int


def uniform_rate(
    cases: Sequence[T],
    measure: Callable[[T], bool],
    *,
    sample: int,
    seed: int = 0,
    confidence: float = 0.95,
) -> UniformRate:
    """The rate in ``sample`` cases drawn from all of them."""
    drawn = min(sample, len(cases))
    picked = random.Random(seed).sample(range(len(cases)), drawn)
    rate = sum(bool(measure(cases[index])) for index in sorted(picked)) / drawn
    correction = 1 - drawn / len(cases)
    half = NormalDist().inv_cdf(0.5 + confidence / 2) * math.sqrt(
        correction * rate * (1 - rate) / max(1, drawn - 1)
    )
    return UniformRate(rate, max(0.0, rate - half), min(1.0, rate + half), drawn)
