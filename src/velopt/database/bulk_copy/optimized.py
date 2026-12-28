"""Load rows with ``COPY``, PostgreSQL's own bulk format.

An ``INSERT`` is planned, started and finished for every row. ``COPY`` is one statement that
reads a stream of rows. In its binary format numbers, times and identifiers travel as the
server stores them, instead of being written as text by one side and parsed by the other.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

import psycopg
from psycopg import sql

#: Types whose Python values always become exactly this type. For others, such as ``numeric``
#: or ``jsonb``, the driver would have to guess, so the server parses text for the whole table.
BINARY_TYPES = frozenset(
    {
        *("bool", "int2", "int4", "int8", "float4", "float8"),
        *("text", "varchar", "bytea", "uuid"),
        *("date", "time", "timestamp", "timestamptz"),
    }
)

_COLUMN_TYPES = """
SELECT a.attname, t.typname
FROM pg_attribute a JOIN pg_type t ON t.oid = a.atttypid
WHERE a.attrelid = %s::regclass AND a.attnum > 0 AND NOT a.attisdropped"""


def copy_rows(
    connection: psycopg.Connection[Any],
    table: str,
    columns: Sequence[str],
    rows: Iterable[Sequence[Any]],
    *,
    binary: bool | None = None,
) -> int:
    """Append ``rows`` to ``table`` and return how many there were.

    ``rows`` may be a generator: it is read while the data is sent, and only a small buffer is
    kept. ``table`` may carry a schema (``schema.table``). ``binary=None`` chooses the binary
    format when every column's type is in :data:`BINARY_TYPES`; ``True`` insists on it.

    The binary format is strict: a value must have the Python type that belongs to the column
    (``int`` for ``bigint``, an aware ``datetime`` for ``timestamptz``), and anything else is a
    ``TypeError`` or similar. ``binary=False`` lets the server convert text such as ``"12"``.

    All or nothing: an error of the server or of ``rows`` leaves no row behind and is raised. A
    transaction that was open before stays usable, because the load runs in a savepoint then.
    Raises ``ValueError`` for an unknown or repeated column, and for a row of the wrong length.
    """
    if not columns or len(set(columns)) != len(columns):
        raise ValueError("columns must be a list of different names")
    name = sql.Identifier(*table.split("."))
    with connection.transaction(), connection.cursor() as cursor:
        types = dict(cursor.execute(_COLUMN_TYPES, (name.as_string(connection),)).fetchall())
        unknown = [column for column in columns if column not in types]
        if unknown:
            raise ValueError(f"{table} has no column {', '.join(unknown)}")
        wanted = [types[column] for column in columns]
        if binary is None:
            binary = BINARY_TYPES.issuperset(wanted)
        query = sql.SQL("COPY {} ({}) FROM STDIN{}").format(
            name,
            sql.SQL(", ").join(map(sql.Identifier, columns)),
            sql.SQL(" (FORMAT BINARY)" if binary else ""),
        )
        count = 0
        with cursor.copy(query) as copy:
            if binary:
                copy.set_types(wanted)
            try:
                for row in rows:
                    if len(row) != len(columns):
                        raise ValueError(f"{len(row)} values for {len(columns)} columns")
                    copy.write_row(row)
                    count += 1
            except Exception as error:
                error.add_note(f"while row {count} was read or sent (the first is row 0)")
                raise
        return count
