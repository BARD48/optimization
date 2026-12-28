"""A table is moved between two connections, by hand and through a pipe."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database._postgres import scratch, unavailable

COLUMNS = ("id", "name", "price", "active", "note", "seen_at")
TYPES = "id bigint, name text, price numeric(10, 2), active boolean, note text, seen_at timestamptz"


@dataclass
class State:
    schemas: list[Any] = field(default_factory=list)
    connections: list[Any] = field(default_factory=list)


def _setup(rows: int) -> State:
    state = State()
    for _ in range(2):
        schema = scratch()
        connection = schema.__enter__().connect()
        connection.execute(f"CREATE TABLE product ({TYPES})")
        state.schemas.append(schema)
        state.connections.append(connection)
    state.connections[0].execute(
        "INSERT INTO product SELECT n, 'name ' || n, n %% 1000 + 0.25, n %% 3 = 0,"
        " repeat(md5(n::text), 3), timestamptz '2024-01-01Z' + n * interval '1 minute'"
        " FROM generate_series(1, %s::int) n",
        (rows,),
    )
    return state


def _teardown(state: State) -> None:
    for connection in state.connections:
        connection.close()
    for schema in state.schemas:
        schema.__exit__(None, None, None)


def _variant(pipe: bool) -> Callable[[State], tuple[Any, ...]]:
    def run(state: State) -> tuple[Any, ...]:
        from velopt.database.copy_pipe import baseline, optimized

        source, target = state.connections
        with target.transaction(force_rollback=True):
            if pipe:
                count = optimized.pipe_table(source, target, "product").rows
            else:
                count = baseline.select_and_insert(source, target, "product", COLUMNS)
            stored = target.execute(
                "SELECT count(*), md5(string_agg(product::text, '|' ORDER BY id)) FROM product"
            ).fetchone()
        return (count, *stored)

    return run


SUITE = Suite(
    technique="database.copy_pipe",
    variants=(
        Variant("select, insert", _variant(False), _setup, _teardown, unavailable),
        Variant("binary pipe", _variant(True), _setup, _teardown, unavailable),
    ),
    datasets={"small": lambda: 200, "medium": lambda: 2_000, "large": lambda: 8_000},
    notes="each run also reads a checksum of the target back, which costs both the same",
)
