"""Several processes, played by one connection each, call two targets on a clock made by hand."""

from __future__ import annotations

import sqlite3
import tempfile
from collections.abc import Callable
from itertools import pairwise
from pathlib import Path
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.shared_spacing import baseline, optimized

PROCESSES = 4
DISTANCE = 1.0
TARGETS = ("mail", "map")
Claim = Callable[[int, str], optimized.Slot | None]


class Data(NamedTuple):
    calls: int


class State(NamedTuple):
    folder: tempfile.TemporaryDirectory[str]
    connections: list[sqlite3.Connection]
    calls: int


class Calls(NamedTuple):
    served: dict[str, int]
    too_close: int


def _setup(data: Data) -> State:
    folder = tempfile.TemporaryDirectory()
    path = Path(folder.name) / "slots.db"
    connections = [sqlite3.connect(path) for _ in range(PROCESSES)]
    connections[0].execute("PRAGMA journal_mode = WAL")
    for connection in connections:
        connection.execute("PRAGMA synchronous = OFF")
    optimized.create_slots(connections[0])
    return State(folder, connections, data.calls)


def _teardown(state: State) -> None:
    for connection in state.connections:
        connection.close()
    state.folder.cleanup()


def _play(state: State, prepare: Callable[[State, Callable[[], float]], Claim]) -> Calls:
    now = 1_000.0
    claim = prepare(state, lambda: now)
    times: dict[str, list[float]] = {target: [] for target in TARGETS}
    for number in range(state.calls):
        now += 0.01
        target = TARGETS[number // PROCESSES % len(TARGETS)]
        slot = claim(number % PROCESSES, target)
        if slot is not None:
            times[target].append(slot.at)
    near = DISTANCE - 1e-5
    return Calls(
        {target: len(starts) for target, starts in times.items()},
        sum(b - a < near for starts in times.values() for a, b in pairwise(sorted(starts))),
    )


def _local(state: State, clock: Callable[[], float]) -> Claim:
    timers = [baseline.LocalSpacing(clock=clock) for _ in range(PROCESSES)]
    return lambda process, target: timers[process].claim_slot(target, DISTANCE, longest_wait=1e6)


def _shared(state: State, clock: Callable[[], float]) -> Claim:
    state.connections[0].execute("DELETE FROM call_slot")
    state.connections[0].commit()

    def claim(process: int, target: str) -> optimized.Slot | None:
        connection = state.connections[process]
        return optimized.claim_slot(connection, target, DISTANCE, longest_wait=1e6, clock=clock)

    return claim


def _variant(name: str, prepare: Any) -> Variant:
    return Variant(name, lambda state: _play(state, prepare), _setup, _teardown)


SUITE = Suite(
    technique="database.shared_spacing",
    variants=(_variant("timer per process", _local), _variant("one row for all", _shared)),
    datasets={"small": lambda: Data(40), "medium": lambda: Data(400), "large": lambda: Data(2_000)},
    equivalent=lambda a, b: a.served == b.served,
    observe=lambda calls: {"too_close": calls.too_close},
    time_is_secondary=True,
    notes=f"{PROCESSES} processes; too_close: calls that start too soon after another",
)
