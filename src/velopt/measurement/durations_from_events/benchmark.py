"""A timer in memory against stored events, for jobs that live through restarts."""

from __future__ import annotations

import random
from collections.abc import Hashable, Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.durations_from_events import baseline, optimized
from velopt.measurement.durations_from_events.optimized import LifeEvent


@dataclass(frozen=True)
class History:
    """``restarts``: before which events the process was started anew."""

    events: list[LifeEvent]
    restarts: frozenset[int]


@dataclass(frozen=True)
class Durations:
    known: dict[Hashable, float]
    unfinished: int
    started: int


def _history(jobs: int) -> History:
    """About forty jobs at a time; a restart now and then; one job in fifty never ends."""
    pick, moments = random.Random(jobs), []
    for number in range(jobs):
        start = float(number)
        moments.append(LifeEvent(number, "start", start))
        if pick.random() >= 0.02:
            moments.append(LifeEvent(number, "end", start + pick.randrange(1, 320) / 4))
    moments.sort(key=lambda event: event.at)
    return History(moments, frozenset(pick.sample(range(len(moments)), jobs // 200)))


def _in_memory(history: History) -> Durations:
    timer, started = baseline.MemoryTimer(), 0
    known: dict[Hashable, float] = {}
    for number, (key, kind, at) in enumerate(history.events):
        if number in history.restarts:
            known.update(timer.durations)
            timer = baseline.MemoryTimer()
        if kind == "start":
            timer.start(key, at)
            started += 1
        else:
            timer.end(key, at)
    known.update(timer.durations)
    return Durations(known, 0, started)


def _from_events(history: History) -> Durations:
    known, unfinished = {}, 0
    for span in optimized.pair_events(history.events):
        if span.outcome == "done" and span.seconds is not None:
            known[span.key] = span.seconds
        elif span.outcome == "open":
            unfinished += 1
    return Durations(known, unfinished, len(known) + unfinished)


def same_where_both_know(expected: Durations, result: Durations) -> bool:
    """Whatever the timer has measured must come out of the events with the same value."""
    return expected.started == result.started and expected.known.items() <= result.known.items()


def _facts(durations: Durations) -> Mapping[str, float]:
    lost = durations.started - len(durations.known) - durations.unfinished
    return {"lost": lost, "unfinished": durations.unfinished, "of": durations.started}


SUITE = Suite(
    technique="measurement.durations_from_events",
    variants=(Variant("timer in memory", _in_memory), Variant("stored events", _from_events)),
    datasets={
        "small": lambda: _history(2_000),
        "medium": lambda: _history(20_000),
        "large": lambda: _history(200_000),
    },
    equivalent=same_where_both_know,
    observe=_facts,
    time_is_secondary=True,
    notes="lost: jobs of which neither a duration nor the lack of an end is known",
)
