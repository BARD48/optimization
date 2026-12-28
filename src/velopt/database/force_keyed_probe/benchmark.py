"""The first 20 documents that are public or shared; every document has ten shares."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database._postgres import scratch, unavailable

QUERY = (
    "SELECT id, title FROM document d WHERE public OR EXISTS"
    " (SELECT 1 FROM share s WHERE s.document = d.id AND s.level >= %s)"
    " ORDER BY id DESC LIMIT 20"
)


@dataclass
class State:
    schema: Any
    connection: Any


def _setup(documents: int) -> State:
    schema = scratch()
    connection = schema.__enter__().connect()
    connection.execute("CREATE TABLE document (id integer PRIMARY KEY, public boolean, title text)")
    connection.execute("CREATE TABLE share (document integer, person integer, level integer)")
    connection.execute(
        "INSERT INTO document SELECT n, n %% 7 = 0, 'title ' || n"
        " FROM generate_series(1, %s::int) n",
        (documents,),
    )
    connection.execute(
        "INSERT INTO share SELECT n %% %s::int + 1, n, n %% 4 FROM generate_series(1, %s::int) n",
        (documents, documents * 10),
    )
    connection.execute("CREATE INDEX ON share (document, level)")
    connection.execute("ANALYZE document, share")
    return State(schema, connection)


def _teardown(state: State) -> None:
    state.connection.close()
    state.schema.__exit__(None, None, None)


def _variant(keyed: bool) -> Callable[[State], list[tuple[Any, ...]]]:
    def run(state: State) -> list[tuple[Any, ...]]:
        from velopt.database.force_keyed_probe import baseline, optimized

        query = optimized.probe_by_key if keyed else baseline.run
        return query(state.connection, QUERY, (2,))

    return run


SUITE = Suite(
    technique="database.force_keyed_probe",
    variants=(
        Variant("planner's choice", _variant(False), _setup, _teardown, unavailable),
        Variant("probe by key", _variant(True), _setup, _teardown, unavailable),
    ),
    datasets={"small": lambda: 5_000, "medium": lambda: 15_000, "large": lambda: 40_000},
    notes="the second one also pays for a transaction and the settings, three round trips",
)
