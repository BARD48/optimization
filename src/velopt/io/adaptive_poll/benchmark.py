"""Hours with one busy stretch each, polled in simulated time.

What counts is the number of polls and how long an event waits to be found. No time passes while
this runs, so the wall time only shows what the calculation itself costs.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.io.adaptive_poll.baseline import FixedSchedule
from velopt.io.adaptive_poll.optimized import PollSchedule

HOUR = 3600.0


@dataclass(frozen=True)
class Outcome:
    found: list[int]
    polls: int
    mean_wait: float


def _events(hours: int) -> list[float]:
    """One busy stretch of 200 events an hour, a second or two apart."""
    pick = random.Random(hours)
    times = []
    for hour in range(hours):
        at = hour * HOUR + pick.uniform(0, HOUR - 600)
        for _ in range(200):
            times.append(at)
            at += pick.uniform(0.2, 3)
    return times


def simulate(events: list[float], schedule: FixedSchedule | PollSchedule) -> Outcome:
    """Poll until every event is found; each poll finds all that happened before it."""
    now, polls, waited = 0.0, 0, 0.0
    found: list[int] = []
    while len(found) < len(events):
        polls += 1
        before = len(found)
        while len(found) < len(events) and events[len(found)] <= now:
            waited += now - events[len(found)]
            found.append(len(found))
        now += schedule.after(len(found) > before)
    return Outcome(found, polls, waited / len(events))


def _adaptive() -> PollSchedule:
    return PollSchedule(1.0, 30.0, random=random.Random(1).random)


def _with(make: Callable[[], FixedSchedule | PollSchedule]) -> Callable[[list[float]], Outcome]:
    return lambda events: simulate(events, make())


SUITE = Suite(
    technique="io.adaptive_poll",
    variants=(
        Variant("every 5 s", _with(lambda: FixedSchedule(5.0))),
        Variant("every 1 s", _with(lambda: FixedSchedule(1.0))),
        Variant("1 to 30 s", _with(_adaptive)),
    ),
    datasets={
        "small": lambda: _events(8),
        "medium": lambda: _events(24),
        "large": lambda: _events(120),
    },
    equivalent=lambda expected, result: expected.found == result.found,
    observe=lambda result: {"polls": result.polls, "mean_wait_s": round(result.mean_wait, 2)},
    time_is_secondary=True,
    notes="simulated time: polls are what the server pays, mean_wait_s is what the user pays",
)
