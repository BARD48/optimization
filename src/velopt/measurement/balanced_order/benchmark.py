"""Rotation against balanced orders, for equal variants of which one spoils the next run."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.balanced_order import baseline, optimized

COST, AFTER_EFFECT = 100.0, 40.0


@dataclass(frozen=True)
class Result:
    runs_each: tuple[int, ...]
    worst_error: float


def measure(orders: Sequence[Sequence[int]], count: int) -> Result:
    """Every variant costs the same, but whatever runs right after variant 0 costs more.

    The result is the largest difference between two variants that a mean would show.
    """
    sums, runs = [0.0] * count, [0] * count
    for order in orders:
        previous = None
        for variant in order:
            sums[variant] += COST + (AFTER_EFFECT if previous == 0 else 0.0)
            runs[variant] += 1
            previous = variant
    means = [total / number for total, number in zip(sums, runs, strict=True)]
    # Variant 0 cannot follow itself, so it is compared with nobody here.
    return Result(tuple(runs), max(means[1:]) - min(means[1:]))


def _with(make: Callable[[Sequence[int]], list[tuple[int, ...]]]) -> Callable[[int], Result]:
    return lambda count: measure(make(range(count)), count)


def _facts(result: Result) -> Mapping[str, float]:
    return {"false_difference_pct": round(100 * result.worst_error / COST, 2)}


SUITE = Suite(
    technique="measurement.balanced_order",
    variants=(
        Variant("rotation", _with(baseline.rotated_orders)),
        Variant("balanced", _with(optimized.balanced_orders)),
    ),
    datasets={"small": lambda: 60, "medium": lambda: 150, "large": lambda: 500},
    equivalent=lambda expected, result: expected.runs_each == result.runs_each,
    observe=_facts,
    time_is_secondary=True,
    notes="false_difference_pct: difference between two equal variants, because one of them "
    "always runs after the variant that leaves something behind",
)
