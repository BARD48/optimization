"""A call of many short phases: all timed, one call in ten, one in a hundred, and none."""

from __future__ import annotations

import contextlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.measurement.sampled_phases import baseline, optimized

PHASES = 20
NAMES = tuple(f"phase {number}" for number in range(PHASES))


@dataclass(frozen=True)
class Outcome:
    value: int
    calls: int
    detailed: int


def work(timer: Any, number: int) -> int:
    """Twenty steps of about a microsecond, each a phase."""
    value = number
    with timer.call("work"):
        for name in NAMES:
            with timer.phase(name):
                value = sum(range(value % 50, 80))
    return value


class NoTimer:
    """What the work costs without any timing."""

    _nothing = contextlib.nullcontext()

    def call(self, name: str) -> contextlib.nullcontext[None]:
        return self._nothing

    phase = call


def _untimed(count: int) -> Outcome:
    timer = NoTimer()
    return Outcome(sum(work(timer, number) for number in range(count)), count, 0)


def _all(count: int) -> Outcome:
    timer = baseline.PhaseTimer()
    value = sum(work(timer, number) for number in range(count))
    return Outcome(value, timer.counts["work"], timer.counts[NAMES[0]])


def _sampled(every: int) -> Callable[[int], Outcome]:
    def run(count: int) -> Outcome:
        sampler = optimized.PhaseSampler(every)
        value = sum(work(sampler, number) for number in range(count))
        report = sampler.report()["work"]
        return Outcome(value, report.calls, report.sampled)

    return run


def _facts(outcome: Outcome) -> Mapping[str, float]:
    return {"detailed_calls": outcome.detailed, "of": outcome.calls}


SUITE = Suite(
    technique="measurement.sampled_phases",
    variants=(
        Variant("time all phases", _all),
        Variant("one call in 10", _sampled(10)),
        Variant("one call in 100", _sampled(100)),
        Variant("no timing at all", _untimed),
    ),
    datasets={"small": lambda: 300, "medium": lambda: 3_000, "large": lambda: 9_000},
    equivalent=lambda a, b: (a.value, a.calls) == (b.value, b.calls),
    observe=_facts,
    notes="the last variant is the work itself, the floor that no timer can go below",
)
