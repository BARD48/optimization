"""Eight workers with four different purposes, all about the same parent."""

from __future__ import annotations

import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database._postgres import scratch, unavailable

PURPOSES = ("mail", "number", "price", "export")
WORKERS = 2  # for each purpose
WORK_SECONDS = 0.003


@dataclass(frozen=True)
class Outcome:
    counters: list[tuple[str, int]]
    side_by_side: int


@dataclass
class State:
    schema: Any
    connections: list[Any]
    threads: ThreadPoolExecutor
    rounds: int


def _setup(rounds: int) -> State:
    schema = scratch()
    db = schema.__enter__()
    connections = [db.connect() for _ in range(len(PURPOSES) * WORKERS)]
    first = connections[0]
    first.execute("CREATE TABLE parent (id integer PRIMARY KEY); INSERT INTO parent VALUES (1)")
    first.execute("CREATE TABLE done (purpose text PRIMARY KEY, times integer)")
    for purpose in PURPOSES:
        first.execute("INSERT INTO done VALUES (%s, 0)", (purpose,))
    return State(schema, connections, ThreadPoolExecutor(len(connections)), rounds)


def _teardown(state: State) -> None:
    state.threads.shutdown()
    for connection in state.connections:
        connection.close()
    state.schema.__exit__(None, None, None)


def _variant(named: bool) -> Callable[[State], Outcome]:
    def run(state: State) -> Outcome:
        from velopt.database.purpose_locks import baseline, optimized

        guard, inside, most = threading.Lock(), 0, 0

        def work(number: int) -> None:
            nonlocal inside, most
            connection, purpose = state.connections[number], PURPOSES[number % len(PURPOSES)]
            for _ in range(state.rounds):
                lock = (
                    optimized.named_lock(connection, purpose, 1)
                    if named
                    else baseline.parent_lock(connection, "parent", 1)
                )
                with lock:
                    with guard:
                        inside += 1
                        most = max(most, inside)
                    # Read, work, write: it counts right only if equal purposes exclude each other.
                    row = connection.execute(
                        "SELECT times, pg_sleep(%s) FROM done WHERE purpose = %s",
                        (WORK_SECONDS, purpose),
                    ).fetchone()
                    connection.execute(
                        "UPDATE done SET times = %s WHERE purpose = %s", (row[0] + 1, purpose)
                    )
                    with guard:
                        inside -= 1

        list(state.threads.map(work, range(len(state.connections))))
        first = state.connections[0]
        counters = first.execute("SELECT purpose, times FROM done ORDER BY purpose").fetchall()
        first.execute("UPDATE done SET times = 0")
        return Outcome(counters, most)

    return run


SUITE = Suite(
    technique="database.purpose_locks",
    variants=(
        Variant("lock the parent", _variant(False), _setup, _teardown, unavailable),
        Variant("lock the purpose", _variant(True), _setup, _teardown, unavailable),
    ),
    datasets={"small": lambda: 1, "medium": lambda: 6, "large": lambda: 20},
    equivalent=lambda a, b: a.counters == b.counters,
    observe=lambda outcome: {"side_by_side": outcome.side_by_side},
    notes=f"{len(PURPOSES)} purposes with {WORKERS} workers each, each step takes"
    f" {WORK_SECONDS * 1000:g} ms on the server",
)
