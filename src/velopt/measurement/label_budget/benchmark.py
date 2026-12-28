"""Counting under any label against counting within a budget, for paths of which many are junk."""

from __future__ import annotations

import random
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.label_budget import baseline, optimized

LIMIT = 50


@dataclass(frozen=True)
class Series:
    counts: Counter[str]
    budget: int | None


def paths(count: int, seed: int = 1) -> list[str]:
    """Two requests in three ask for one of 40 real pages, the third for a random path."""
    pick = random.Random(seed)
    real = ["/", "/login", "/search", *(f"/page/{number}" for number in range(37))]
    weights = [1 / (rank + 1) for rank in range(len(real))]
    known = pick.choices(real, weights, k=count)
    return [page if pick.random() < 2 / 3 else f"/{pick.randrange(16**8):08x}" for page in known]


def _any_label(requests: list[str]) -> Series:
    return Series(baseline.count_by_label(requests), None)


def _budget(requests: list[str]) -> Series:
    budget = optimized.LabelBudget(LIMIT)
    counts: Counter[str] = Counter()
    for path in requests:
        counts[budget.label(path)] += 1
    return Series(counts, LIMIT)


def same_counts(expected: Series, result: Series) -> bool:
    """The same total, and the same count for every label that has a place of its own."""
    return expected.counts.total() == result.counts.total() and all(
        count == expected.counts[label]
        for label, count in result.counts.items()
        if label != "other"
    )


def _facts(series: Series) -> Mapping[str, float]:
    return {"series": len(series.counts), "counted": series.counts.total()}


SUITE = Suite(
    technique="measurement.label_budget",
    variants=(Variant("any label", _any_label), Variant("label budget", _budget)),
    datasets={
        "small": lambda: paths(10_000),
        "medium": lambda: paths(100_000),
        "large": lambda: paths(400_000),
    },
    equivalent=same_counts,
    observe=_facts,
    time_is_secondary=True,
    notes="series: what the process and the metrics system have to keep; counted must stay equal",
)
