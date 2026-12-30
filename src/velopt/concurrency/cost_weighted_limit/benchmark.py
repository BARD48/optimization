"""Pages that make many cheap reads and now and then an expensive export."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.concurrency.cost_weighted_limit import baseline, optimized

COSTS = {"read": 1.0, "export": 10.0}
PERIOD = 60.0
EXPORTS_A_PERIOD = 6
Traffic = list[tuple[float, str]]


@dataclass(frozen=True)
class Outcome:
    calm: list[bool]
    reads: int
    reads_refused: int
    work: float


def _mixed(seconds: int) -> Traffic:
    pick = random.Random(seconds)
    reads = [(pick.uniform(0, seconds), "read") for _ in range(seconds)]
    exports = [(pick.uniform(0, seconds), "export") for _ in range(seconds // 4)]
    return sorted(reads + exports)


def _exports(seconds: int) -> Traffic:
    """Only the dearest class: both limits then count the same."""
    pick = random.Random(seconds + 1)
    return sorted((pick.uniform(0, seconds), "export") for _ in range(seconds // 4))


def _run(make: Callable[[Callable[[], float]], object]) -> Callable[[tuple], Outcome]:
    def decide(traffic: Traffic) -> list[bool]:
        now = 0.0
        limit = make(lambda: now)
        answers = []
        for now, kind in traffic:  # noqa: B007 - the clock above reads it
            answers.append(limit.charge("page", kind).allowed)  # type: ignore[attr-defined]
        return answers

    def run(both: tuple[Traffic, Traffic]) -> Outcome:
        mixed, only_exports = both
        passed = decide(mixed)
        return Outcome(
            decide(only_exports),
            sum(kind == "read" for _, kind in mixed),
            sum(kind == "read" and not ok for (_, kind), ok in zip(mixed, passed, strict=True)),
            sum(COSTS[kind] for (_, kind), ok in zip(mixed, passed, strict=True) if ok),
        )

    return run


def _data(seconds: int) -> tuple[Traffic, Traffic]:
    return _mixed(seconds), _exports(seconds)


SUITE = Suite(
    technique="concurrency.cost_weighted_limit",
    variants=(
        Variant(
            "one per request",
            # Set for the worst case, a period of exports only.
            _run(lambda clock: baseline.RequestCounter(EXPORTS_A_PERIOD, PERIOD, clock=clock)),
        ),
        Variant(
            "units by cost",
            _run(
                lambda clock: optimized.WeightedAllowance(
                    COSTS,
                    capacity=EXPORTS_A_PERIOD * COSTS["export"],
                    period=PERIOD,
                    clock=clock,
                )
            ),
        ),
    ),
    datasets={
        "small": lambda: _data(600),
        "medium": lambda: _data(6000),
        "large": lambda: _data(60000),
    },
    equivalent=lambda expected, result: expected.calm == result.calm,
    observe=lambda outcome: {
        "reads_refused": outcome.reads_refused / outcome.reads,
        "work_admitted": outcome.work,
    },
    time_is_secondary=True,
    notes="both limits bound the same worst case of work; the clock is simulated",
)
