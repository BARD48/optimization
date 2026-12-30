"""Fetch large binary values in the binary format of the protocol.

In the text format, which is what drivers ask for unless told otherwise, a ``bytea`` value is sent
as hexadecimal: two characters for each byte, written by the server and read back by the client.
The binary format sends the bytes. It is asked for per query and holds for every column of the
result, and not every type can be read in it: psycopg hands the raw bytes of a type it does not
know to the program as ``bytes``, without a word. So the types are checked before the rows are read.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, LiteralString

import psycopg
from psycopg.pq import Format

# Anonymous records: psycopg reads them, but their fields come in other types than in text.
_RECORDS = (2249, 2287)


class UnreadableColumns(TypeError):
    """Columns of a result that psycopg cannot read faithfully in the binary format.

    ``columns`` holds their names and type numbers. Cast them in the query (``::text``), leave the
    query in the text format, or register the type (for an enum, ``psycopg.types.enum``).
    """

    def __init__(self, columns: Sequence[tuple[str, int]]) -> None:
        listed = ", ".join(f"{name} (type {oid})" for name, oid in columns)
        super().__init__(f"no faithful binary loader for: {listed}")
        self.columns = tuple(columns)


def fetch_binary(
    connection: psycopg.Connection[Any],
    query: LiteralString,
    params: Sequence[Any] | Mapping[str, Any] | None = None,
) -> list[Any]:
    """The rows of one statement, received in the binary format.

    Use it for queries that select large binary values; other queries gain nothing. Rows are made
    by the row factory of the connection. A statement that returns no rows gives ``[]``.

    Raises :class:`UnreadableColumns` after the statement has run and before a row is converted.
    Some types have no binary form in the server at all (``aclitem``); then psycopg raises
    ``UndefinedFunction``. The connection is used as it is: open a transaction around the call if
    a refused writing statement must not stay.
    """
    with connection.cursor(binary=True) as cursor:
        cursor.execute(query, params)
        if cursor.description is None:
            return []
        unreadable = [
            (column.name, column.type_code)
            for column in cursor.description
            if column.type_code in _RECORDS
            or cursor.adapters.get_loader(column.type_code, Format.BINARY) is None
        ]
        if unreadable:
            raise UnreadableColumns(unreadable)
        return cursor.fetchall()
