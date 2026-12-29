"""Rows are inserted into a table with five indexes that nobody uses, and without them."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database._postgres import scratch, unavailable

UNUSED = ("place, id", "amount", "note", "lower(place)", "amount, note")


@dataclass
class State:
    schema: Any
    connection: Any
    rows: int
    first: int = 1


class Result(NamedTuple):
    table: tuple[Any, ...]
    indexes: int


def _setup(drop: bool) -> Callable[[int], State]:
    def setup(rows: int) -> State:
        schema = scratch()
        db = schema.__enter__()
        connection = db.connect()
        connection.execute(
            "CREATE TABLE visit (id bigint PRIMARY KEY, place text, amount integer, note text)"
        )
        for columns in UNUSED:
            connection.execute(f"CREATE INDEX ON visit ({columns})")
        if drop:
            from velopt.database.unused_index import optimized

            first = optimized.read_usage(connection)
            found = optimized.find_unused(connection, first, shortest_window=timedelta(0))
            for index in found.unused:
                if index.name.startswith(db.name):
                    optimized.drop_with_restore(connection, index, keep=len)
        return State(schema, connection, rows)

    return setup


def _teardown(state: State) -> None:
    state.connection.close()
    state.schema.__exit__(None, None, None)


def _run(state: State) -> Result:
    first, state.first = state.first, state.first + state.rows
    state.connection.execute(
        "INSERT INTO visit SELECT n, 'place ' || n * 7919 %% 997, n * 31 %% 5000, md5(n::text)"
        " FROM generate_series(%s::bigint, %s::bigint) n",
        (first, state.first - 1),
    )
    table = state.connection.execute(
        "SELECT count(*), min(length(note)) FROM visit WHERE id >= %s", (first,)
    ).fetchone()
    indexes = state.connection.execute(
        "SELECT count(*) FROM pg_index WHERE indrelid = 'visit'::regclass"
    ).fetchone()
    return Result(table, indexes[0])


SUITE = Suite(
    technique="database.unused_index",
    variants=(
        Variant("keep all", _run, _setup(False), _teardown, unavailable),
        Variant("drop unused", _run, _setup(True), _teardown, unavailable),
    ),
    datasets={"small": lambda: 500, "medium": lambda: 5_000, "large": lambda: 30_000},
    equivalent=lambda a, b: a.table == b.table,
    observe=lambda result: {"indexes": result.indexes},
    notes="measures the inserts; finding and dropping belong to the preparation",
)
