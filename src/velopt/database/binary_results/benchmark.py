"""Binary values of several sizes through a relay that counts the bytes."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database._postgres import scratch, unavailable

QUERY = "SELECT id, data FROM blob ORDER BY id"


class Result(NamedTuple):
    rows: list[tuple[Any, ...]]
    received: int


@dataclass
class State:
    opened: list[Any]
    connection: Any
    relay: Any


def _setup(shape: tuple[int, int]) -> State:
    import psycopg

    from velopt.database.binary_results.relay import counted

    rows, size = shape
    schema = scratch()
    db = schema.__enter__()
    relaying = counted(db.dsn)
    relay = relaying.__enter__()
    connection = psycopg.connect(relay.dsn, autocommit=True)
    connection.execute(
        "CREATE TABLE blob AS SELECT n AS id,"
        " substr(decode(repeat(md5(n::text), %s::int / 16 + 1), 'hex'), 1, %s::int) AS data"
        " FROM generate_series(1, %s::int) n",
        (size, size, rows),
    )
    return State([relaying, schema], connection, relay)


def _teardown(state: State) -> None:
    state.connection.close()
    for context in state.opened:
        context.__exit__(None, None, None)


def _variant(binary: bool) -> Callable[[State], Result]:
    def run(state: State) -> Result:
        from velopt.database.binary_results import baseline, optimized

        fetch = optimized.fetch_binary if binary else baseline.fetch_binary
        before = state.relay.received
        rows = fetch(state.connection, QUERY)
        return Result(rows, state.relay.received - before)

    return run


SUITE = Suite(
    technique="database.binary_results",
    variants=(
        Variant("text", _variant(False), _setup, _teardown, unavailable),
        Variant("binary", _variant(True), _setup, _teardown, unavailable),
    ),
    # (rows, bytes of each value). The last one has values too small to matter.
    datasets={
        "small": partial(tuple, (20, 50_000)),
        "medium": partial(tuple, (40, 250_000)),
        "large": partial(tuple, (40, 1_000_000)),
        "tiny values": partial(tuple, (2_000, 4)),
    },
    equivalent=lambda a, b: a.rows == b.rows,
    observe=lambda result: {"bytes_received": result.received},
    notes="counted at a relay on 127.0.0.1; a real network makes the bytes cost more",
)
