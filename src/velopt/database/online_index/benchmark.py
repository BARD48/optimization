"""An index is built while another connection writes without a break."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database._postgres import scratch, unavailable


@dataclass(frozen=True)
class Outcome:
    index: tuple[Any, ...]
    rows: int
    longest_write_ms: float
    writes: int


@dataclass
class State:
    rows: int
    schema: Any
    builder: Any
    writer: Any


def _setup(rows: int) -> State:
    schema = scratch()
    db = schema.__enter__()
    builder, writer = db.connect(), db.connect()
    builder.execute("CREATE TABLE item (id bigint, title text)")
    builder.execute(
        "INSERT INTO item SELECT n, md5(n::text) FROM generate_series(1, %s) n", (rows,)
    )
    builder.execute("ANALYZE item")
    return State(rows, schema, builder, writer)


def _teardown(state: State) -> None:
    state.builder.close()
    state.writer.close()
    state.schema.__exit__(None, None, None)


def _variant(online: bool) -> Callable[[State], Outcome]:
    def run(state: State) -> Outcome:
        from velopt.database.online_index import baseline, optimized

        longest, writes = 0.0, 0
        done, started = threading.Event(), threading.Event()

        def write() -> None:
            nonlocal longest, writes
            while not done.is_set():
                start = time.perf_counter()
                state.writer.execute("INSERT INTO item VALUES (-1, 'new')")
                longest = max(longest, time.perf_counter() - start)
                writes += 1
                started.set()

        thread = threading.Thread(target=write)
        thread.start()
        started.wait(10)
        build = optimized.ensure_index if online else baseline.create_index
        build(state.builder, "item", "item_title", "(lower(title))")
        done.set()
        thread.join()
        index = state.builder.execute(
            "SELECT indisvalid, split_part(pg_get_indexdef(indexrelid), ' USING ', 2)"
            " FROM pg_index WHERE indexrelid = 'item_title'::regclass"
        ).fetchone()
        state.builder.execute("DROP INDEX item_title")
        state.builder.execute("DELETE FROM item WHERE id = -1")
        kept = state.builder.execute("SELECT count(*) FROM item").fetchone()
        return Outcome(index, kept[0], longest * 1000, writes)

    return run


SUITE = Suite(
    technique="database.online_index",
    variants=(
        Variant("create if not exists", _variant(False), _setup, _teardown, unavailable),
        Variant("ensure_index", _variant(True), _setup, _teardown, unavailable),
    ),
    datasets={
        "small": lambda: 2_000,
        "medium": lambda: 20_000,
        "large": lambda: 60_000,
    },
    equivalent=lambda a, b: a.index == b.index and a.rows == b.rows,
    observe=lambda outcome: {
        "longest_write_ms": outcome.longest_write_ms,
        "writes": outcome.writes,
    },
    time_is_secondary=True,
    notes="an online build takes longer; what matters is how long a write has to wait",
)
