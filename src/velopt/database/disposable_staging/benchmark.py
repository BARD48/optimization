"""An import into a live table with three indexes; a tenth of the rows is there already."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database._postgres import scratch, unavailable

COLUMNS = ("id", "place", "amount", "note")


@dataclass
class State:
    schema: Any
    connection: Any
    rows: list[tuple[Any, ...]]


def _setup(count: int) -> State:
    schema = scratch()
    connection = schema.__enter__().connect()
    connection.execute(
        "CREATE TABLE visit (id bigint PRIMARY KEY, place text, amount integer, note text)"
    )
    connection.execute("CREATE INDEX ON visit (place, id)")
    connection.execute("CREATE INDEX ON visit (amount)")
    rows = [
        (n * 7919 % 1_000_003, f"place {n % 97}", n % 1000, f"note {n} " * 5) for n in range(count)
    ]
    connection.cursor().executemany("INSERT INTO visit VALUES (%s, %s, %s, %s)", rows[::10])
    return State(schema, connection, rows)


def _teardown(state: State) -> None:
    state.connection.close()
    state.schema.__exit__(None, None, None)


def _variant(staging: bool) -> Callable[[State], tuple[Any, ...]]:
    def run(state: State) -> tuple[Any, ...]:
        from velopt.database.disposable_staging import baseline, optimized

        load: Any = optimized.load_through_staging if staging else baseline.insert_rows
        load(state.connection, "visit", COLUMNS, state.rows, key=["id"])
        row: tuple[Any, ...] = state.connection.execute(
            "SELECT count(*), sum(id), sum(amount), sum(length(note)) FROM visit"
        ).fetchone()
        return row

    return run


SUITE = Suite(
    technique="database.disposable_staging",
    variants=(
        Variant("row by row", _variant(False), _setup, _teardown, unavailable),
        Variant("staging", _variant(True), _setup, _teardown, unavailable),
    ),
    datasets={"small": lambda: 300, "medium": lambda: 3_000, "large": lambda: 8_000},
    notes="the network is this machine; a longer way makes statements per row dearer",
)
