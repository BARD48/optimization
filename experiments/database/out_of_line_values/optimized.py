"""Force long values out of the rows of a table.

PostgreSQL handles rows above about 2 kB by itself: it compresses the longest values first, and
moves them to a second table only if the row is still too long. Between the two lies a case that
hurts: values that fit after compression stay in the row, and every scan of the small columns
beside them walks over their pages. This tells the server to move them out in any case.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, LiteralString

import psycopg
from psycopg import sql

# How the server abbreviates the four kinds in its catalog.
_KINDS = {"p": "plain", "m": "main", "e": "external", "x": "extended"}


@dataclass(frozen=True)
class Storage:
    """``kind`` is ``external`` (apart, never compressed), ``extended`` (the default), ``main`` or
    ``plain``. ``row_target`` is the size in bytes that a long row is reduced to; about 2000 is the
    default, given here as ``None``."""

    kind: str
    row_target: int | None


def store_apart(
    connection: psycopg.Connection[Any], table: str, column: str, *, compressed: bool = False
) -> Storage:
    """Keep long values of ``column`` in the second table, from the next write on.

    Without ``compressed`` they are stored as they are, so that parts of them can be read without
    the rest. With it they are compressed and moved out nevertheless, which is done by lowering
    the size that rows of this *table* are reduced to. That concerns its other long columns, too.

    Only values in rows of more than about 2 kB are moved; the server does not look at shorter
    rows. Rows that exist stay as they are until the value itself is written again. The table is
    locked exclusively for a moment. Returns what the catalog says afterwards.
    """
    name = sql.Identifier(*table.split("."))
    kind: LiteralString = "EXTENDED" if compressed else "EXTERNAL"
    # 128 is the least that the server accepts.
    target: LiteralString = (
        "SET (toast_tuple_target = 128)" if compressed else ("RESET (toast_tuple_target)")
    )
    with connection.transaction():
        connection.execute(
            sql.SQL(f"ALTER TABLE {{}} ALTER COLUMN {{}} SET STORAGE {kind}, {target}").format(
                name, sql.Identifier(column)
            )
        )
        return read_storage(connection, table, column)


def read_storage(connection: psycopg.Connection[Any], table: str, column: str) -> Storage:
    """What holds for the next write to ``column``. Raises ``ValueError`` if there is none."""
    name = sql.Identifier(*table.split(".")).as_string(connection)
    row = connection.execute(
        "SELECT a.attstorage::text, (SELECT option_value::int"
        " FROM pg_options_to_table(c.reloptions) WHERE option_name = 'toast_tuple_target')"
        " FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid"
        " WHERE c.oid = %s::regclass AND a.attname = %s AND a.attnum > 0",
        (name, column),
    ).fetchone()
    if row is None:
        raise ValueError(f"{table} has no column {column}")
    return Storage(_KINDS[row[0]], row[1])
