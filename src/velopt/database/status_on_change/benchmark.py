"""A worker reports once a second; its status changes now and then; a reader looks each time."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.status_on_change import baseline, optimized

SILENCE = 30.0
WRITE = (
    "INSERT INTO worker VALUES ('w1', ?, ?) ON CONFLICT (name)"
    " DO UPDATE SET state = excluded.state, at = excluded.at"
)


class Seen(NamedTuple):
    states: list[str]
    alarms: int
    noticed_the_end: bool
    writes: int


def _open(ticks: int) -> tuple[sqlite3.Connection, int]:
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE worker (name TEXT PRIMARY KEY, state TEXT, at REAL)")
    return connection, ticks


def _run(make: Callable[[Any, Callable[[], float]], Any]) -> Callable[[Any], Seen]:
    def run(state: tuple[sqlite3.Connection, int]) -> Seen:
        connection, ticks = state
        now = 0.0

        def write(text: str) -> None:
            with connection:
                connection.execute(WRITE, (text, now))

        def read(at: float) -> tuple[str, bool]:
            text, written = connection.execute("SELECT state, at FROM worker").fetchone()
            return text, optimized.is_silent(at - written, longest_silence=SILENCE, tick=1.0)

        reporter = make(write, lambda: now)
        states, alarms, writes = [], 0, 0
        for tick in range(ticks):
            now = float(tick)
            writes += reporter.report(f"job {tick // 75}" if tick % 75 < 20 else "idle")
            if tick % 10 == 9:
                text, silent = read(now + 0.9)
                states.append(text)
                alarms += silent
        return Seen(states, alarms, read(now + 2 * SILENCE)[1], writes)

    return run


def _on_change(write: Any, clock: Callable[[], float]) -> Any:
    return optimized.StatusWriter(write, longest_silence=SILENCE, clock=clock)


SUITE = Suite(
    technique="database.status_on_change",
    variants=(
        Variant(
            "every tick",
            _run(lambda write, _: baseline.EveryTick(write)),
            _open,
            lambda state: state[0].close(),
        ),
        Variant("on change", _run(_on_change), _open, lambda state: state[0].close()),
    ),
    datasets={"small": lambda: 300, "medium": lambda: 3_000, "large": lambda: 20_000},
    equivalent=lambda a, b: a[:3] == b[:3],
    observe=lambda seen: {"writes": seen.writes},
    time_is_secondary=True,
    notes="the database is in memory; on a disk or behind a network each write costs far more",
)
