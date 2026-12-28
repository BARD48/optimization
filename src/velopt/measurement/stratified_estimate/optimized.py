"""Estimate a rate from a fixed number of cases per stratum, weighted back to each one's share.

A uniform sample holds rare cases only as often as they occur, so a small and costly class is
hardly seen. Drawing more of it by hand gets it seen, and then the plain average no longer is the
overall rate. A stratified sample does both properly: a fixed number from every stratum, and each
stratum's rate counted with the share it has in the whole.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from statistics import NormalDist
from typing import TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class StratumRate:
    """``size`` cases in the stratum, ``drawn`` of them measured, ``hits`` of those true."""

    size: int
    drawn: int
    hits: int
    weight: float

    @property
    def rate(self) -> float | None:
        return self.hits / self.drawn if self.drawn else None


@dataclass(frozen=True)
class StratifiedRate:
    """The overall ``rate`` with its interval, and the figures of each stratum beside it."""

    rate: float
    low: float
    high: float
    confidence: float
    strata: dict[str, StratumRate]

    @property
    def measured(self) -> int:
        return sum(stratum.drawn for stratum in self.strata.values())


def stratified_rate(
    strata: Mapping[str, Sequence[T]],
    measure: Callable[[T], bool],
    *,
    per_stratum: int | Mapping[str, int],
    seed: int = 0,
    confidence: float = 0.95,
) -> StratifiedRate:
    """Measure ``per_stratum`` cases of each stratum (all, if it has fewer) and combine them.

    ``strata`` must hold **every** case of the population, so that the sizes, and with them the
    weights, are exact. ``per_stratum`` is one number or one per stratum, at least 2, so that there
    is a spread to speak of. The same ``seed`` draws the same cases.

    The interval is a normal one from the weighted variance with the finite population correction;
    a stratum that was drawn completely adds no uncertainty. To keep a stratum with 0 or all hits
    from looking certain, its variance uses ``(hits + 1) / (drawn + 2)``. It is approximate, and
    too narrow when rates are very near 0 or 1 and few cases are drawn.

    Raises ``ValueError`` for a population without cases or a bad setting; errors of ``measure``
    pass through.
    """
    if not 0 < confidence < 1:
        raise ValueError("confidence must be between 0 and 1")
    total = sum(len(cases) for cases in strata.values())
    if total == 0:
        raise ValueError("there are no cases")
    figures: dict[str, StratumRate] = {}
    rate = variance = 0.0
    for name, cases in strata.items():
        wanted = per_stratum if isinstance(per_stratum, int) else per_stratum[name]
        if wanted < 2:
            raise ValueError(f"per_stratum for {name!r} must be at least 2")
        size = len(cases)
        drawn = min(wanted, size)
        picked = random.Random(f"{seed}:{name}").sample(range(size), drawn)
        hits = sum(bool(measure(cases[index])) for index in sorted(picked))
        weight = size / total
        figures[name] = StratumRate(size, drawn, hits, weight)
        if not drawn:
            continue
        rate += weight * hits / drawn
        if drawn < size:
            assumed = (hits + 1) / (drawn + 2)
            variance += weight**2 * (1 - drawn / size) * assumed * (1 - assumed) / (drawn - 1)
    half = NormalDist().inv_cdf(0.5 + confidence / 2) * math.sqrt(variance)
    return StratifiedRate(rate, max(0.0, rate - half), min(1.0, rate + half), confidence, figures)
