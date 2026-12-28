"""Export the tables one after the other in one transaction."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from typing import IO, Any

import psycopg
from psycopg import IsolationLevel, sql


def export_tables(
    connect: Callable[[], psycopg.Connection[Any]],
    tables: Sequence[str],
    open_sink: Callable[[str], AbstractContextManager[IO[bytes]]],
) -> dict[str, int]:
    """Copy every table into its sink and return the numbers of rows.

    The transaction sees the database as it was at one moment, so the tables fit together.
    """
    rows = {}
    with connect() as connection:
        connection.autocommit = False
        connection.isolation_level = IsolationLevel.REPEATABLE_READ
        connection.read_only = True
        for table in tables:
            name = sql.Identifier(*table.split("."))
            with connection.cursor() as cursor:
                query = sql.SQL("COPY (TABLE {}) TO STDOUT").format(name)
                with open_sink(table) as sink, cursor.copy(query) as copy:
                    for chunk in copy:
                        sink.write(chunk)
                rows[table] = cursor.rowcount
    return rows
