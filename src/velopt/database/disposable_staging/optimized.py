"""Bring many rows into a live table by way of an unlogged one.

The rows first go into a table without indexes, and without a write-ahead log, by ``COPY``. From
there the server moves them itself, in batches that commit one by one. A crash can empty the
staging table, which does not matter: it holds nothing that cannot be loaded again. The live
table is written in the normal, durable way.
"""

from __future__ import annotations

import contextlib
import secrets
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

import psycopg
from psycopg import sql

_PREFIX = "velopt_staging_"

_OWN_TABLES = """
SELECT c.relname FROM pg_class c
WHERE c.relnamespace = (SELECT relnamespace FROM pg_class WHERE oid = %s::regclass)
  AND c.relkind = 'r' AND c.relpersistence = 'u' AND starts_with(c.relname, %s)
  AND pg_has_role(c.relowner, 'USAGE')"""


@dataclass(frozen=True)
class StagedLoad:
    """What a run did. ``loaded - added`` rows were there already, or came twice."""

    loaded: int
    added: int
    batches: int
    leftovers: int


def _lock(connection: psycopg.Connection[Any], name: str) -> bool:
    """Mark a staging table as in use. The mark goes when the session does, however it ends."""
    row = connection.execute(
        "SELECT pg_try_advisory_lock(hashtextextended(%s, 0))", (name,)
    ).fetchone()
    return bool(row and row[0])


def _drop(connection: psycopg.Connection[Any], schema: str, name: str) -> None:
    connection.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(sql.Identifier(schema, name)))
    connection.execute("SELECT pg_advisory_unlock(hashtextextended(%s, 0))", (name,))


def _remove_leftovers(connection: psycopg.Connection[Any], target: str, schema: str) -> int:
    """Drop the staging tables whose run is gone. A run that is alive holds the lock of its own."""
    removed = 0
    for (name,) in connection.execute(_OWN_TABLES, (target, _PREFIX)).fetchall():
        if _lock(connection, name):
            _drop(connection, schema, name)
            removed += 1
    return removed


def load_through_staging(
    connection: psycopg.Connection[Any],
    table: str,
    columns: Sequence[str],
    rows: Iterable[Sequence[Any]],
    *,
    key: Sequence[str],
    batch_pages: int = 500,
) -> StagedLoad:
    """Add the ``rows`` whose ``key`` is not in ``table`` yet.

    ``connection`` must be in autocommit mode and outside a transaction, because every batch is a
    transaction of its own. A batch is ``batch_pages`` pages of the staging table, of usually
    8 kB. ``key`` names the columns of a unique constraint or index of the table.

    Nothing reaches the live table before all rows are loaded, so an error in ``rows``, or a value
    of a wrong type, leaves it untouched. An error while the rows are moved leaves whole batches
    behind; calling again with the same rows adds only the missing ones. Rows that exist are not
    changed. If a key comes twice in ``rows``, one of them is stored.

    The staging table has a new name in every run and is dropped at the end. One that a crash left
    behind is dropped by the next run in the same schema. Runs side by side do not disturb each
    other.
    """
    if not columns or not key:
        raise ValueError("columns and key must not be empty")
    if batch_pages < 1:
        raise ValueError("batch_pages must be at least 1")
    idle = psycopg.pq.TransactionStatus.IDLE
    if not connection.autocommit or connection.info.transaction_status != idle:
        raise ValueError("the connection must be in autocommit mode and outside a transaction")
    live = sql.Identifier(*table.split("."))
    target = live.as_string(connection)
    where = connection.execute(
        "SELECT nspname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
        " WHERE c.oid = %s::regclass",
        (target,),
    ).fetchone()
    assert where is not None  # the cast raises for a table that does not exist
    schema = where[0]
    leftovers = _remove_leftovers(connection, target, schema)

    name = _PREFIX + secrets.token_hex(8)
    staging = sql.Identifier(schema, name)
    names = sql.SQL(", ").join(map(sql.Identifier, columns))
    keys = sql.SQL(", ").join(map(sql.Identifier, key))
    # A range of pages is found without an index. Rows go in by key, so that two runs that meet
    # wait for each other in one direction and cannot deadlock.
    move = sql.SQL(
        "INSERT INTO {live} ({names}) SELECT {names} FROM {staging}"
        " WHERE ctid >= {low}::tid AND ctid < {high}::tid ORDER BY {keys}"
        " ON CONFLICT ({keys}) DO NOTHING"
    )

    def part(first: int) -> sql.Composed:
        low, high = f"({first},0)", f"({first + batch_pages},0)"
        return move.format(live=live, names=names, staging=staging, keys=keys, low=low, high=high)

    _lock(connection, name)
    try:
        connection.execute(
            sql.SQL("CREATE UNLOGGED TABLE {} AS SELECT {} FROM {} WITH NO DATA").format(
                staging, names, live
            )
        )
        # Planning it once shows now, and not after the load, that a column or the key is wrong.
        connection.execute(sql.SQL("EXPLAIN ") + part(0))
        with connection.cursor() as cursor:
            with cursor.copy(sql.SQL("COPY {} FROM STDIN").format(staging)) as copy:
                for row in rows:
                    copy.write_row(row)
            loaded = cursor.rowcount
        connection.execute(sql.SQL("ANALYZE {}").format(staging))
        size = connection.execute(
            "SELECT pg_relation_size(%s::regclass) / current_setting('block_size')::int",
            (staging.as_string(connection),),
        ).fetchone()
        added = batches = 0
        for first in range(0, size[0] if size else 0, batch_pages):
            added += connection.execute(part(first)).rowcount
            batches += 1
        return StagedLoad(loaded, added, batches, leftovers)
    finally:
        # Without a connection there is nothing to do here: the next run finds the table.
        with contextlib.suppress(psycopg.OperationalError):
            _drop(connection, schema, name)
