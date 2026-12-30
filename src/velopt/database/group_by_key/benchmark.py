"""Documents with long texts and ten parts each, with and without a declared key."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database._postgres import scratch, unavailable
from velopt.database.group_by_key.example import ARGUMENTS, grouping_keys, prepare


class Result(NamedTuple):
    rows: list[tuple[Any, ...]]
    key_columns: int


@dataclass
class State:
    schema: Any
    connection: Any


def _setup(shape: tuple[int, bool]) -> State:
    documents, declared = shape
    schema = scratch()
    db = schema.__enter__()
    connection = db.connect()
    prepare(connection, documents, declared=declared)
    return State(schema, connection)


def _teardown(state: State) -> None:
    state.connection.close()
    state.schema.__exit__(None, None, None)


_PLAIN = (
    "SELECT p.id, p.title, p.body, count(c.doc) FROM doc p LEFT JOIN part c ON c.doc = p.id"
    " GROUP BY p.id, p.title, p.body"
)


def _variant(first: bool) -> Callable[[State], Result]:
    def run(state: State) -> Result:
        from velopt.database.group_by_key import baseline, optimized

        ask = optimized.aggregated_rows if first else baseline.aggregated_rows
        rows = ask(state.connection, "doc", "part", **ARGUMENTS)
        query = optimized.aggregated_query("doc", "part", **ARGUMENTS) if first else _PLAIN
        keys = grouping_keys(state.connection, query)
        return Result(rows, max(line.count(",") + 1 for line in keys))

    return run


SUITE = Suite(
    technique="database.group_by_key",
    variants=(
        Variant("group by everything", _variant(False), _setup, _teardown, unavailable),
        Variant("children first", _variant(True), _setup, _teardown, unavailable),
    ),
    # (documents, whether the primary key is declared). With it the server narrows the key itself.
    datasets={
        "small": partial(tuple, (500, False)),
        "medium": partial(tuple, (2_000, False)),
        "large": partial(tuple, (8_000, False)),
        "declared key": partial(tuple, (2_000, True)),
    },
    equivalent=lambda a, b: a.rows == b.rows,
    observe=lambda result: {"grouping_key_columns": result.key_columns},
    notes="ten parts for each document, a text of some kilobytes each",
)
