"""Several queries, one connection, one moment.

Each query on its own sees the database as it is when it starts. Between two of them others can
commit, and the answers no longer fit together. Inside one read transaction all queries see the
same state, and only one connection is needed.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from typing import Any

Query = str | tuple[str, Sequence[Any] | Mapping[str, Any]]


@contextmanager
def _one_moment(connection: sqlite3.Connection) -> Iterator[None]:
    """All reads inside see one state of the data. An open transaction already gives that."""
    if connection.in_transaction:
        yield
        return
    try:
        connection.execute("BEGIN")
        yield
    finally:
        if connection.in_transaction:
            connection.execute("ROLLBACK")  # it only read, so there is nothing to commit


def read_together(
    connection: sqlite3.Connection, queries: Mapping[str, Query]
) -> dict[str, list[Any]]:
    """Run the ``queries`` in order and return the rows of each under its name.

    A query is a SELECT statement, or a pair of the statement and its parameters. All of them see
    the state of the database at the first read, whatever others commit meanwhile. Rows have the
    form the connection is set to (``row_factory``).

    With a transaction already open the queries become part of it: they see its own changes and
    the state from which it started, and it stays open. An error of any query passes through, and
    no transaction of this function is left behind. ``ValueError`` for a statement without rows,
    such as an UPDATE. Use the connection in one thread at a time.
    """
    results: dict[str, list[Any]] = {}
    with _one_moment(connection):
        for name, query in queries.items():
            sql, parameters = (query, ()) if isinstance(query, str) else query
            cursor = connection.execute(sql, parameters)
            if cursor.description is None:
                raise ValueError(f"query {name!r} is not a SELECT statement")
            results[name] = cursor.fetchall()
    return results
