"""Offers with a beginning and an end; the clock ticks all day, and few dates are reached."""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.caching.due_transitions import baseline
from velopt.caching.due_transitions.optimized import Transition, TransitionClock

START = 1_700_000_000.0


class Plan(NamedTuple):
    offers: list[tuple[float, float]]
    ticks: int
    moves: list[tuple[int, int, float]]  # at this tick, this offer gets another end


class Outcome(NamedTuple):
    events: list[list[tuple[int, float]]]  # what became due at each tick
    calls: int


def make(offers: int, ticks: int) -> Plan:
    """The dates are spread over ten times the period that is observed. One tick is a minute."""
    pick = random.Random(offers)
    span = ticks * 600
    dates = [START + pick.randrange(span) for _ in range(offers)]
    moves = [
        (pick.randrange(ticks), pick.randrange(offers), START + pick.randrange(span))
        for _ in range(offers // 20)
    ]
    return Plan([(date, date + pick.randrange(1, span)) for date in dates], ticks, sorted(moves))


def _with(create: Callable[..., Any]) -> Callable[[Plan], Outcome]:
    def run(plan: Plan) -> Outcome:
        now = START
        events: list[list[tuple[int, float]]] = []
        calls = 0

        def on_due(due: list[Transition[int]], position: float) -> None:
            nonlocal calls
            calls += 1
            events[-1] = sorted((one.item, one.at) for one in due)

        clock = create(on_due, position=START, clock=lambda: now)
        for number, dates in enumerate(plan.offers):
            clock.schedule(number, dates)
        moves = iter([*plan.moves, (plan.ticks, 0, 0.0)])
        tick, offer, end = next(moves)
        for minute in range(plan.ticks):
            while tick == minute:
                clock.schedule(offer, (plan.offers[offer][0], end))
                tick, offer, end = next(moves)
            now = START + 60 * (minute + 1)
            events.append([])
            clock.tick()
        return Outcome(events, calls)

    return run


SUITE = Suite(
    technique="caching.due_transitions",
    variants=(
        Variant("look at all dates", _with(baseline.ScanningClock)),
        Variant("wait for the next date", _with(TransitionClock)),
    ),
    datasets={
        "small": lambda: make(200, 200),
        "medium": lambda: make(2_000, 400),
        "large": lambda: make(3_000, 900),
    },
    equivalent=lambda expected, result: expected.events == result.events,
    observe=lambda outcome: {
        "dates_reached": sum(map(len, outcome.events)),
        "events": outcome.calls,
    },
    notes="loading the dates, changing some of them, and one tick a minute",
)
