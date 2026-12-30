"""A score of eight terms over a jsonb object in each row, for the rows of one group."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database._postgres import scratch, unavailable
from velopt.database.unpack_once.example import long_value_pages

TERMS = 8
SELECT = "id, " + " + ".join(f"(unpacked.weights->>'t{n}')::int" for n in range(TERMS))


class Result(NamedTuple):
    rows: list[tuple[Any, ...]]
    pages: int


@dataclass
class State:
    schema: Any
    connection: Any


def _setup(shape: tuple[int, int]) -> State:
    rows, keys = shape
    schema = scratch()
    db = schema.__enter__()
    connection = db.connect()
    connection.execute(
        "CREATE TABLE doc AS SELECT d AS id, d %% 4 AS part,"
        " (SELECT jsonb_object_agg('t' || n, (n * d) %% 1000) FROM generate_series(0, %s::int) n)"
        " AS weights FROM generate_series(1, %s::int) d",
        (keys, rows),
    )
    connection.execute("VACUUM ANALYZE doc")
    return State(schema, connection)


def _teardown(state: State) -> None:
    state.connection.close()
    state.schema.__exit__(None, None, None)


def _variant(copy: bool) -> Callable[[State], Result]:
    def run(state: State) -> Result:
        from velopt.database.unpack_once import baseline, optimized

        ask = optimized.unpacked_rows if copy else baseline.unpacked_rows
        before = long_value_pages(state.connection)
        rows = ask(
            state.connection,
            "doc",
            SELECT,
            copies={"weights": "jsonb"},
            where="part = 1",
            tail="ORDER BY id",
        )
        return Result(rows, long_value_pages(state.connection) - before)

    return run


SUITE = Suite(
    technique="database.unpack_once",
    variants=(
        Variant("every term", _variant(False), _setup, _teardown, unavailable),
        Variant("one copy", _variant(True), _setup, _teardown, unavailable),
    ),
    # (rows, keys of each object). The last one has short values, which nothing has to unpack.
    datasets={
        "small": partial(tuple, (400, 400)),
        "medium": partial(tuple, (1_200, 800)),
        "large": partial(tuple, (2_000, 1600)),
        "short values": partial(tuple, (2_000, 10)),
    },
    equivalent=lambda a, b: a.rows == b.rows,
    observe=lambda result: {"long_value_pages": result.pages},
    notes=f"{TERMS} terms from one object, for a quarter of the rows",
)
