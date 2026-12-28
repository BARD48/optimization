"""Many stored decisions, a change of rules, and requests that keep coming."""

from __future__ import annotations

import hashlib
import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.caching.redo_within_budget import baseline, optimized

PER_TICK = 100
BUDGET = 20
#: the number of items, and the items asked for in each tick after the change
Load = tuple[int, list[list[int]]]


@dataclass(frozen=True)
class Outcome:
    final: list[int]
    most_in_a_tick: int
    old_served: int


def _load(items: int) -> Load:
    pick = random.Random(items)
    return items, [[pick.randrange(items) for _ in range(PER_TICK)] for _ in range(items // BUDGET)]


def _decide(key: int, version: int) -> int:
    return hashlib.sha256(f"{key}:{version}".encode()).digest()[0]


def _run(budgeted: bool) -> Callable[[Load], Outcome]:
    def run(load: Load) -> Outcome:
        items, ticks = load
        made = 0
        now = 0.0

        def decide(key: int, version: int) -> int:
            nonlocal made
            made += 1
            return _decide(key, version)

        store: Any = (
            optimized.RuleRefresh(decide, budget=BUDGET, period=1.0, clock=lambda: now)
            if budgeted
            else baseline.DropOnChange(decide)
        )
        for key in range(items):
            store.get(key)
        store.set_version(2)
        most = old = 0
        for asked in ticks:
            now += 1.0
            before = made
            for key in asked:
                old += not store.get(key).current
            if budgeted:
                store.redo()
            most = max(most, made - before)
        # Whatever is left is redone after the measured ticks.
        while budgeted and store.counts()[1]:
            now += 1.0
            store.redo()
        return Outcome([store.get(key).value for key in range(items)], most, old)

    return run


SUITE = Suite(
    technique="caching.redo_within_budget",
    variants=(Variant("drop and remake", _run(False)), Variant("redo by budget", _run(True))),
    datasets={
        "small": lambda: _load(200),
        "medium": lambda: _load(1000),
        "large": lambda: _load(3000),
    },
    equivalent=lambda expected, result: expected.final == result.final,
    observe=lambda outcome: {
        "most_decisions_in_a_tick": outcome.most_in_a_tick,
        "answers_under_old_rules": outcome.old_served,
    },
    time_is_secondary=True,
    notes="the price of the flat load is answers under old rules for a while",
)
