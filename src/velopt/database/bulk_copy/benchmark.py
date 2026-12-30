"""Loading the same rows with INSERT, with COPY as text and with binary COPY."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import records
from velopt.database._postgres import scratch, unavailable

COLUMNS = ("id", "name", "score", "active", "note", "seen_at")


@dataclass
class State:
    schema: Any
    connection: Any
    rows: list[tuple[Any, ...]]


def rows(count: int) -> list[tuple[Any, ...]]:
    start = datetime(2024, 1, 1, tzinfo=UTC)
    return [
        (r["id"], r["name"], r["score"], r["active"], r["note"], start + timedelta(minutes=r["id"]))
        for r in records(count)
    ]


def _setup(data: list[tuple[Any, ...]]) -> State:
    schema = scratch()
    db = schema.__enter__()
    connection = db.connect()
    connection.execute(
        "CREATE TABLE event (id bigint, name text, score float8, active boolean, note text,"
        " seen_at timestamptz)"
    )
    return State(schema, connection, data)


def _teardown(state: State) -> None:
    state.connection.close()
    state.schema.__exit__(None, None, None)


def _variant(load: str) -> Callable[[State], tuple[Any, ...]]:
    def run(state: State) -> tuple[Any, ...]:
        from velopt.database.bulk_copy import baseline, optimized

        connection = state.connection
        with connection.transaction(force_rollback=True):
            if load == "insert":
                count = baseline.insert_rows(connection, "event", COLUMNS, state.rows)
            else:
                binary = load == "binary"
                count = optimized.copy_rows(connection, "event", COLUMNS, state.rows, binary=binary)
            stored = connection.execute(
                "SELECT count(*), md5(string_agg(event::text, '|' ORDER BY id)) FROM event"
            ).fetchone()
        return (count, *stored)

    return run


SUITE = Suite(
    technique="database.bulk_copy",
    variants=(
        Variant("executemany", _variant("insert"), _setup, _teardown, unavailable),
        Variant("copy, text", _variant("text"), _setup, _teardown, unavailable),
        Variant("copy, binary", _variant("binary"), _setup, _teardown, unavailable),
    ),
    datasets={
        "small": lambda: rows(100),
        "medium": lambda: rows(1_000),
        "large": lambda: rows(3_000),
    },
    notes="each run also reads a checksum of the table back, which costs all variants the same",
)
