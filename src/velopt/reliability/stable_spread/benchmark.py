"""Hourly jobs: how many of them start in the same second?"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.reliability.stable_spread import baseline
from velopt.reliability.stable_spread.optimized import next_run

PERIOD = 3600
NOW = 1_000_000_000.5


@dataclass(frozen=True)
class Starts:
    """The two next starts of each job."""

    first: list[int]
    second: list[int]


def _plan(when: Callable[[str, int, float], int]) -> Callable[[list[str]], Starts]:
    def run(names: list[str]) -> Starts:
        first = [when(name, PERIOD, NOW) for name in names]
        second = [when(name, PERIOD, time) for name, time in zip(names, first, strict=True)]
        return Starts(first, second)

    return run


def _once_per_period(expected: Starts, result: Starts) -> bool:
    """Every job runs once within the next period, and then again exactly one period later."""
    return all(
        len(starts.first) == len(expected.first)
        and all(NOW < start <= NOW + PERIOD for start in starts.first)
        and all(b - a == PERIOD for a, b in zip(starts.first, starts.second, strict=True))
        for starts in (expected, result)
    )


def _names(count: int) -> list[str]:
    return [f"job-{number}" for number in range(count)]


SUITE = Suite(
    technique="reliability.stable_spread",
    variants=(Variant("full hour", _plan(baseline.next_run)), Variant("spread", _plan(next_run))),
    datasets={
        "small": lambda: _names(1_000),
        "medium": lambda: _names(10_000),
        "large": lambda: _names(50_000),
    },
    equivalent=_once_per_period,
    observe=lambda starts: {"most_in_one_second": max(Counter(starts.first).values())},
    time_is_secondary=True,
)
