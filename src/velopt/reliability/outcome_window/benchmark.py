"""Counters since the start against a window, on a long good past, an outage and a recovery."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.reliability.outcome_window.baseline import TotalCounters
from velopt.reliability.outcome_window.optimized import Health, OutcomeWindow


@dataclass(frozen=True)
class History:
    """Mostly good outcomes with single failures, then an outage, then a good phase."""

    outcomes: list[bool]
    outage_at: int
    outage_end: int


def history(count: int) -> History:
    pick = random.Random(count)
    start, end = count * 6 // 10, count * 7 // 10
    outcomes = [
        pick.random() < (0.05 if start <= number < end else 0.97) for number in range(count)
    ]
    outcomes[0] = False  # the very first call fails: common right after a start
    return History(outcomes, start, end)


@dataclass(frozen=True)
class Watched:
    recorded: int
    final: Health
    false_alarms: int
    outcomes_until_noticed: int


def _watch(make: Callable[[], TotalCounters | OutcomeWindow]) -> Callable[[History], Watched]:
    def run(past: History) -> Watched:
        watcher = make()
        alarms = [
            number
            for number, ok in enumerate(past.outcomes)
            if watcher.record(ok) is Health.FAILING
        ]
        during = [n for n in alarms if past.outage_at <= n < past.outage_end]
        noticed = during[0] - past.outage_at if during else past.outage_end - past.outage_at
        return Watched(len(past.outcomes), watcher.health, len(alarms) - len(during), noticed)

    return run


SUITE = Suite(
    technique="reliability.outcome_window",
    variants=(
        Variant("totals since the start", _watch(TotalCounters)),
        Variant("last 50 outcomes", _watch(OutcomeWindow)),
    ),
    datasets={
        "small": lambda: history(10_000),
        "medium": lambda: history(40_000),
        "large": lambda: history(150_000),
    },
    equivalent=lambda a, b: (a.recorded, a.final) == (b.recorded, b.final),
    observe=lambda result: {
        "false_alarms": result.false_alarms,
        "outcomes_until_noticed": result.outcomes_until_noticed,
    },
    time_is_secondary=True,
    notes="outcomes_until_noticed equal to the length of the outage means: never noticed",
)
