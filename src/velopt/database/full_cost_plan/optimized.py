"""The time of a statement, including the part that ``EXPLAIN ANALYZE`` leaves out.

``EXPLAIN ANALYZE`` runs the statement and throws the rows away before they are written out. Long
values that are stored apart from their row are then never fetched, and no value is turned into
the bytes that a client gets. For a query that returns documents or vectors, that can be most of
the work. PostgreSQL 17 can include it (``SERIALIZE``). For older servers the statement is run
once more and its complete answer is timed from here.
"""

from __future__ import annotations

import time
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal, LiteralString

import psycopg


@dataclass(frozen=True)
class FullCost:
    """What one run cost.

    ``run_ms`` is the whole run, and ``output_ms`` the part of it that wrote out the result;
    ``output_bytes`` is how large that was. With ``measured_by == "client"`` the output includes
    the way to the client, and ``output_ms`` is the difference between two runs, so take several
    measurements before you believe a small one. ``plan`` is the tree of ``EXPLAIN (FORMAT JSON)``.
    """

    plan: dict[str, Any]
    run_ms: float
    output_ms: float
    output_bytes: int
    measured_by: Literal["server", "client"]


def explain_with_output(
    connection: psycopg.Connection[Any],
    query: LiteralString,
    params: Sequence[Any] = (),
    *,
    binary: bool = False,
    measured_by: Literal["server", "client"] | None = None,
) -> FullCost:
    """Run ``query`` with its real ``params``, measure all of it, and roll it back.

    ``binary`` is the format of the result; choose the one your program reads. ``measured_by`` is
    chosen by the version of the server, and only needed to compare the two ways.

    The statement really runs, for a write as well, in a transaction or a savepoint that is always
    rolled back. What a rollback does not undo stays: numbers taken from sequences, and whatever
    functions do outside of the database. By the client's way it runs twice. Only a single
    statement is accepted; the server refuses a text with several before running any.
    """
    able = connection.info.server_version >= 170_000
    if measured_by == "server" and not able:
        raise ValueError("SERIALIZE needs PostgreSQL 17 or later")
    if measured_by == "client" or not able:
        return _by_client(connection, query, params, binary)
    serialize: LiteralString = "SERIALIZE BINARY" if binary else "SERIALIZE TEXT"
    explained = _explain(connection, serialize, query, params)
    output = explained["Serialization"]
    return FullCost(
        explained["Plan"],
        explained["Execution Time"],
        output["Time"],
        output["Output Volume"] * 1024,
        "server",
    )


def _explain(
    connection: psycopg.Connection[Any],
    option: LiteralString,
    query: LiteralString,
    params: Sequence[Any],
) -> dict[str, Any]:
    with connection.transaction(force_rollback=True):
        # Asking for a binary answer makes sure that the text is sent as one statement: without
        # parameters it would otherwise be a script, and only its first part explained.
        row = connection.execute(
            f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON, {option}) {query}",
            params or None,
            binary=True,
            prepare=False,
        ).fetchone()
    assert row is not None  # EXPLAIN always answers with one row
    explained: dict[str, Any] = row[0][0]
    return explained


def _by_client(
    connection: psycopg.Connection[Any],
    query: LiteralString,
    params: Sequence[Any],
    binary: bool,
) -> FullCost:
    # Clocks for every node would make the explained run slower than the plain one below.
    explained = _explain(connection, "TIMING OFF", query, params)
    with connection.transaction(force_rollback=True), connection.cursor(binary=binary) as cursor:
        start = time.perf_counter()
        # Returns when all rows are here. None of them has become a Python object yet.
        cursor.execute(query, params or None, prepare=False)
        spent = (time.perf_counter() - start) * 1000
        size, result = 0, cursor.pgresult
        if result is not None:
            for row in range(result.ntuples):
                for column in range(result.nfields):
                    size += len(result.get_value(row, column) or b"")
    output = max(0.0, spent - explained["Execution Time"])
    return FullCost(explained["Plan"], spent, output, size, "client")
