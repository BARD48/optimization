"""Counters with a long history: some hundred changes, and a read after every fifth."""

from __future__ import annotations

import random
import sqlite3
from collections.abc import Callable
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.delta_counter import baseline, optimized

KEYS = 10
CHANGES = 300


class Prepared(NamedTuple):
    connection: sqlite3.Connection
    counter: Any


class Counted(NamedTuple):
    values: list[int]
    steps: int


def _open(make: Callable[[sqlite3.Connection], Any]) -> Callable[[int], Prepared]:
    def setup(history: int) -> Prepared:
        connection = sqlite3.connect(":memory:")
        counter = make(connection)
        counter.create()
        for number in range(history):
            counter.add(number % KEYS)
        if isinstance(counter, optimized.DeltaCounter):
            counter.fold()
        connection.commit()
        return Prepared(connection, counter)

    return setup


def run(prepared: Prepared) -> Counted:
    """Change and read, fold once in the middle, and undo it all for the next run."""
    connection, counter = prepared
    pick = random.Random(7)
    values, ticks = [], 0

    def tick() -> int:
        nonlocal ticks
        ticks += 1
        return 0

    connection.execute("BEGIN")
    connection.set_progress_handler(tick, 100)
    for number in range(CHANGES):
        counter.add(pick.randrange(KEYS), pick.choice((1, 1, -1)))
        if number % 5 == 0:
            values.append(counter.value(pick.randrange(KEYS)))
        if number == CHANGES // 2 and isinstance(counter, optimized.DeltaCounter):
            counter.fold()
    connection.set_progress_handler(None, 0)
    connection.rollback()
    return Counted(values, ticks * 100)


def _close(prepared: Prepared) -> None:
    prepared.connection.close()


SUITE = Suite(
    technique="database.delta_counter",
    variants=(
        Variant("recount", run, setup=_open(baseline.RecountCounter), teardown=_close),
        Variant("one row per key", run, setup=_open(baseline.HotRowCounter), teardown=_close),
        Variant("total and deltas", run, setup=_open(optimized.DeltaCounter), teardown=_close),
    ),
    datasets={"small": lambda: 5_000, "medium": lambda: 50_000, "large": lambda: 200_000},
    equivalent=lambda a, b: a.values == b.values,
    observe=lambda counted: {"vm_steps": counted.steps},
    notes="one writer: the waiting on a shared row, which deltas avoid, does not show here",
)
