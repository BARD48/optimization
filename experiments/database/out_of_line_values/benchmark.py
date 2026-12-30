"""One scan over a small column and one over the long texts beside it."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database._postgres import scratch, unavailable


@dataclass
class State:
    schema: Any
    connection: Any


class Result(NamedTuple):
    answers: tuple[Any, Any]
    narrow_pages: int
    wide_pages: int


def _setup(way: str) -> Callable[[int], State]:
    def setup(rows: int) -> State:
        from experiments.database.out_of_line_values import baseline, optimized

        schema = scratch()
        connection = schema.__enter__().connect()
        connection.execute("CREATE TABLE doc (id integer, amount integer, body text)")
        if way == "default":
            baseline.store_as_the_server_likes(connection, "doc", "body")
        else:
            optimized.store_apart(connection, "doc", "body", compressed=way == "compressed")
        # From 1 kB to 10 kB, and compressible to less than half, like ordinary text.
        connection.execute(
            "INSERT INTO doc SELECT n, n %% 100, (SELECT string_agg('word' || (n * i) %% 997, ' ')"
            " FROM generate_series(1, 150 + n * 37 %% 1200) i) FROM generate_series(1, %s::int) n",
            (rows,),
        )
        connection.execute("ANALYZE doc")
        return State(schema, connection)

    return setup


def _teardown(state: State) -> None:
    state.connection.close()
    state.schema.__exit__(None, None, None)


def _run(state: State) -> Result:
    answers, pages = [], []
    for query in ("SELECT sum(amount) FROM doc", "SELECT sum(hashtext(body)) FROM doc"):
        answers.append(state.connection.execute(query).fetchone()[0])
        row = state.connection.execute(
            f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {query}"
        ).fetchone()
        plan = row[0][0]["Plan"]
        pages.append(plan["Shared Hit Blocks"] + plan["Shared Read Blocks"])
    return Result((answers[0], answers[1]), *pages)


SUITE = Suite(
    technique="database.out_of_line_values",
    variants=(
        Variant("server decides", _run, _setup("default"), _teardown, unavailable),
        Variant("apart", _run, _setup("apart"), _teardown, unavailable),
        Variant("apart, compressed", _run, _setup("compressed"), _teardown, unavailable),
    ),
    datasets={"small": lambda: 100, "medium": lambda: 1_000, "large": lambda: 4_000},
    equivalent=lambda a, b: a.answers == b.answers,
    observe=lambda r: {"narrow_pages": r.narrow_pages, "wide_pages": r.wide_pages},
    time_is_secondary=True,
    notes="pages visited by a scan of a small column, and by one that needs the long texts",
)
