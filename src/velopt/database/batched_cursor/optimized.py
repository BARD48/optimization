"""Read a result in batches of rows from one running statement.

One statement sees one state of the database from its first row to its last, however long the
reader takes. So the batches fit together, and only one of them is in memory at a time.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Generator, Mapping, Sequence
from contextlib import closing
from typing import Any


def _batches(
    connection: sqlite3.Connection,
    sql: str,
    parameters: Sequence[Any] | Mapping[str, Any],
    size: int,
) -> Generator[list[Any], None, None]:
    with closing(connection.execute(sql, parameters)) as cursor:
        while batch := cursor.fetchmany(size):
            yield batch


def iter_batches(
    connection: sqlite3.Connection,
    sql: str,
    parameters: Sequence[Any] | Mapping[str, Any] = (),
    *,
    size: int = 1000,
) -> Generator[list[Any], None, None]:
    """Yield the rows of the query ``sql`` in lists of at most ``size``, in the query's order.

    The query starts with the first batch and its cursor is closed after the last one, on an
    error, and when the generator is closed. A ``for`` loop that ends early drops the generator,
    which closes it on CPython; ``contextlib.closing`` does it at a known point everywhere.

    Raises ``ValueError`` for a ``size`` below 1; errors of the database pass through. Use it on
    the thread that may use ``connection``. Do not change the tables being read through the same
    connection in the meantime: the database does not say which of the changes the query will see.
    """
    if size < 1:
        raise ValueError("size must be at least 1")
    return _batches(connection, sql, parameters, size)
