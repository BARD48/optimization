"""Many jobs report for a day of simulated time. Some report errors, some die without a word."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.reliability.dead_man_switch.baseline import ErrorAlerts
from velopt.reliability.dead_man_switch.optimized import ExpectedSigns

EVERY = 60  # seconds between two reports of a job


@dataclass(frozen=True)
class Day:
    jobs: int
    rounds: int
    failing: dict[str, int]  # the round in which a job begins to report errors
    dying: dict[str, int]  # the round from which on nothing is heard of it


@dataclass(frozen=True)
class Outcome:
    failing: frozenset[str]  # jobs with an alert because of an error
    silent: frozenset[str]  # jobs with an alert because nothing was heard
    dead: int


def _errors_only(day: Day) -> Outcome:
    alerted: set[str] = set()
    alerts = ErrorAlerts(lambda name, state: alerted.add(name))
    names = [f"job-{number}" for number in range(day.jobs)]
    for number in range(day.rounds):
        for name in names:
            if number < day.dying.get(name, day.rounds):
                alerts.report(name, number < day.failing.get(name, day.rounds))
    return Outcome(frozenset(alerted), frozenset(), len(day.dying))


def _with_signs(day: Day) -> Outcome:
    alerted: set[str] = set()
    silent: set[str] = set()
    now = [0.0]
    alerts = ErrorAlerts(lambda name, state: alerted.add(name))
    signs = ExpectedSigns(lambda event: silent.add(event.name), clock=lambda: now[0])
    names = [f"job-{number}" for number in range(day.jobs)]
    for name in names:
        signs.expect(name, EVERY, grace=EVERY / 2)
    for number in range(day.rounds):
        now[0] = number * EVERY
        for name in names:
            if number < day.dying.get(name, day.rounds):
                alerts.report(name, number < day.failing.get(name, day.rounds))
                signs.sign(name)
        signs.check()
    return Outcome(frozenset(alerted), frozenset(silent), len(day.dying))


def _day(jobs: int, rounds: int) -> Callable[[], Day]:
    def make() -> Day:
        pick = random.Random(jobs)
        names = [f"job-{number}" for number in range(jobs)]
        chosen = pick.sample(names, k=jobs // 5)
        half = len(chosen) // 2
        return Day(
            jobs,
            rounds,
            failing={name: pick.randrange(rounds // 2) for name in chosen[:half]},
            dying={name: pick.randrange(rounds // 2) for name in chosen[half:]},
        )

    return make


SUITE = Suite(
    technique="reliability.dead_man_switch",
    variants=(
        Variant("alert on errors", _errors_only),
        Variant("plus expected signs", _with_signs),
    ),
    datasets={"small": _day(20, 100), "medium": _day(100, 300), "large": _day(300, 1_000)},
    equivalent=lambda expected, result: expected.failing == result.failing,
    observe=lambda outcome: {"dead_jobs": outcome.dead, "noticed": len(outcome.silent)},
    time_is_secondary=True,
    notes="alerts about errors must be the same; the difference is who notices the dead jobs",
)
