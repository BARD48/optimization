"""Two writers write batches over shared keys, or each over keys of its own.

A batch that the server ends with a deadlock is sent again, as a caller would do it. Where the
role may set it, ``deadlock_timeout`` is made short, so that a deadlock costs less time here than
on a server with the default of one second.
"""

from __future__ import annotations

import contextlib
import random
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database._postgres import scratch, unavailable

WRITERS = 2
ROUNDS = 8
ATTEMPTS = 50


@dataclass(frozen=True)
class Load:
    batches: int
    size: int
    shared: bool


@dataclass(frozen=True)
class Outcome:
    totals: list[tuple[int, int]]
    deadlocks: int
    batches_sent: int


@dataclass
class State:
    schema: Any
    connections: list[Any]
    threads: ThreadPoolExecutor
    batches: list[list[list[tuple[int, int]]]]  # for each writer, its batches


def _batches(load: Load) -> list[list[list[tuple[int, int]]]]:
    made = []
    for writer in range(WRITERS):
        pick = random.Random(writer)
        start = 0 if load.shared else writer * load.size * 2
        keys = range(start, start + load.size * 2)
        made.append(
            [[(key, 1) for key in pick.sample(keys, load.size)] for _ in range(load.batches)]
        )
    return made


def _setup(load: Load) -> State:
    import psycopg

    schema = scratch()
    db = schema.__enter__()
    connections = [db.connect() for _ in range(WRITERS)]
    connections[0].execute("CREATE TABLE tally (id integer PRIMARY KEY, seen integer)")
    for connection in connections:
        with contextlib.suppress(psycopg.errors.InsufficientPrivilege):
            connection.execute("SET deadlock_timeout = '50ms'")
    return State(schema, connections, ThreadPoolExecutor(WRITERS), _batches(load))


def _teardown(state: State) -> None:
    state.threads.shutdown()
    for connection in state.connections:
        connection.close()
    state.schema.__exit__(None, None, None)


def _variant(ordered: bool) -> Callable[[State], Outcome]:
    def run(state: State) -> Outcome:
        import psycopg

        from velopt.database.ordered_writes import baseline, keep_last, optimized

        write = optimized.upsert_in_order if ordered else baseline.upsert_as_given
        first = state.connections[0]
        first.execute("TRUNCATE tally")
        start = threading.Barrier(WRITERS)

        def work(writer: int) -> tuple[int, int]:
            deadlocks = sent = 0
            for batch in state.batches[writer]:
                start.wait(30)  # the writers begin each batch together
                for _ in range(ATTEMPTS):
                    sent += 1
                    try:
                        write(
                            state.connections[writer],
                            "tally",
                            ["id"],
                            ["seen"],
                            batch,
                            merge=keep_last,
                        )
                        break
                    except psycopg.errors.DeadlockDetected:
                        deadlocks += 1
                else:
                    raise RuntimeError("a batch deadlocked every time")
            return deadlocks, sent

        counts = list(state.threads.map(work, range(WRITERS)))
        totals = first.execute("SELECT id, seen FROM tally ORDER BY id").fetchall()
        return Outcome(totals, sum(d for d, _ in counts), sum(s for _, s in counts))

    return run


SUITE = Suite(
    technique="database.ordered_writes",
    variants=(
        Variant("order of the input", _variant(False), _setup, _teardown, unavailable),
        Variant("one order for all", _variant(True), _setup, _teardown, unavailable),
    ),
    datasets={
        "small": lambda: Load(ROUNDS, 20, shared=True),
        "medium": lambda: Load(ROUNDS, 200, shared=True),
        "large": lambda: Load(ROUNDS, 1_000, shared=True),
        "apart": lambda: Load(ROUNDS, 200, shared=False),
    },
    equivalent=lambda a, b: a.totals == b.totals,
    observe=lambda done: {"deadlocks": done.deadlocks, "batches_sent": done.batches_sent},
    notes="apart: the writers never share a key, so there is nothing to order; how often the"
    " input order deadlocks depends on timing",
)
