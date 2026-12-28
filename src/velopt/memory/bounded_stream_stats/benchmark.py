"""Summarise a stream of numbers with and without a list of them."""

from __future__ import annotations

import math
import random
from array import array
from typing import Any

from velopt.bench import Suite, Variant
from velopt.memory.bounded_stream_stats import baseline, optimized

TOP = 10


def _values(count: int) -> array[float]:
    pick = random.Random(count)
    return array("d", (pick.gauss(1000, 25) for _ in range(count)))


def _one_pass(values: array[float]) -> baseline.Summary:
    stats = optimized.RunningStats(values, top=TOP)
    return baseline.Summary(
        stats.count, stats.mean, stats.variance, stats.minimum, stats.maximum, stats.largest()
    )


def _close(expected: baseline.Summary, result: baseline.Summary) -> bool:
    def exact(summary: baseline.Summary) -> tuple[Any, ...]:
        return summary.count, summary.minimum, summary.maximum, summary.top

    return exact(expected) == exact(result) and all(
        math.isclose(a or 0, b or 0, rel_tol=1e-9)
        for a, b in ((expected.mean, result.mean), (expected.variance, result.variance))
    )


SUITE = Suite(
    technique="memory.bounded_stream_stats",
    variants=(
        Variant("list, statistics module", lambda values: baseline.summarise(iter(values), TOP)),
        Variant(
            "list, float sums", lambda values: baseline.summarise(iter(values), TOP, exact=False)
        ),
        Variant("one pass", _one_pass),
    ),
    datasets={
        "small": lambda: _values(5000),
        "medium": lambda: _values(50_000),
        "large": lambda: _values(200_000),
    },
    equivalent=_close,
    notes="mean and variance agree to nine digits, everything else exactly",
)
