"""Samples of 1, 5 and 20 percent of the same ids, drawn on two days."""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.measurement.nested_sample.baseline import RandomSampler
from velopt.measurement.nested_sample.optimized import NestedSampler

SHARES = (0.01, 0.05, 0.2)

Sampler = Callable[[float, int], Any]


@dataclass(frozen=True)
class Outcome:
    ids: list[str]
    #: For each day, the samples of the three shares.
    days: tuple[tuple[frozenset[str], ...], ...]

    def common(self, first: Iterable[str], second: Iterable[str]) -> float:
        """The part of the first sample that is also in the second, in percent."""
        first = set(first)
        return round(100 * len(first & set(second)) / len(first), 1) if first else 100.0


def make_ids(count: int) -> list[str]:
    return [f"document-{number}" for number in range(count)]


def _through(sampler: Sampler) -> Callable[[list[str]], Outcome]:
    def run(ids: list[str]) -> Outcome:
        days = tuple(
            tuple(frozenset(sampler(share, day).pick(ids)) for share in SHARES) for day in (1, 2)
        )
        return Outcome(ids, days)

    return run


def fair(expected: Outcome, result: Outcome) -> bool:
    """Every sample is part of the ids and as large as its share says, up to chance."""
    if expected.ids != result.ids:
        return False
    known, count = set(result.ids), len(result.ids)
    return all(
        sample <= known
        and abs(len(sample) - share * count) <= 6 * math.sqrt(share * (1 - share) * count) + 1
        for outcome in (expected, result)
        for day in outcome.days
        for share, sample in zip(SHARES, day, strict=True)
    )


SUITE = Suite(
    technique="measurement.nested_sample",
    variants=(
        Variant(
            "a random number each",
            # Another seed each time, as without any, but the figures stay the same.
            _through(lambda share, day: RandomSampler(share, seed=hash((share, day)))),
        ),
        Variant("the digest of the id", _through(lambda share, day: NestedSampler(share))),
    ),
    datasets={
        "small": lambda: make_ids(2_000),
        "medium": lambda: make_ids(10_000),
        "large": lambda: make_ids(40_000),
    },
    equivalent=fair,
    observe=lambda outcome: {
        "small_in_large_pct": outcome.common(outcome.days[0][0], outcome.days[0][2]),
        "same_next_day_pct": outcome.common(outcome.days[0][2], outcome.days[1][2]),
    },
    time_is_secondary=True,
    notes="a digest costs more than a random number; both are cheap next to what is sampled",
)
