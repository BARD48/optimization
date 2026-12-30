"""Asking for the oldest item while others arrive, are taken from the front and are cancelled."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.measurement.oldest_waiting import baseline, optimized


@dataclass(frozen=True)
class Traffic:
    """``waiting`` items at the start; then an arrival, a removal and a question, each time."""

    waiting: int
    removals: list[int]


def _traffic(waiting: int, rounds: int) -> Traffic:
    pick, present, removals = random.Random(waiting), list(range(waiting)), []
    for number in range(rounds):
        present.append(waiting + number)
        # Mostly the first in line; one in ten is cancelled somewhere in the middle.
        place = pick.randrange(len(present)) if pick.random() < 0.1 else 0
        removals.append(present.pop(place))
    return Traffic(waiting, removals)


def _play(make: Callable[..., Any]) -> Callable[[Traffic], list[Any]]:
    def run(traffic: Traffic) -> list[Any]:
        now = [0.0]
        queue = make(clock=lambda: now[0])
        for number in range(traffic.waiting):
            now[0] += 1.0
            queue.add(number)
        answers = []
        for number, removed in enumerate(traffic.removals, traffic.waiting):
            now[0] += 1.0
            queue.add(number)
            queue.remove(removed)
            answers.append(queue.oldest())
        return answers

    return run


SUITE = Suite(
    technique="measurement.oldest_waiting",
    variants=(
        Variant("look at all", _play(baseline.ScannedWaiting)),
        Variant("kept in order", _play(optimized.OldestWaiting)),
    ),
    datasets={
        "small": lambda: _traffic(100, 500),
        "medium": lambda: _traffic(1_000, 1_000),
        "large": lambda: _traffic(8_000, 800),
    },
)
