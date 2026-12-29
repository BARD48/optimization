"""Let every writer of the same rows take their locks in the same order.

Two transactions that insert or update overlapping rows, each in the order of its own input, can
each hold a row that the other wants next. The server ends one of them with a deadlock, and all
its work has to be done again. If every writer goes through its rows sorted by the conflict key,
the one that comes later only waits behind the earlier one.

The order has to be the same for all writers, whether Python or the database computes it. Text
is therefore ordered by its bytes: the order of Python's strings, and of ``COLLATE "C"`` in a
UTF-8 database.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from datetime import date, datetime
from typing import Any
from uuid import UUID

import psycopg
from psycopg import sql

#: Types for which Python and the database agree on the order.
_KEY_TYPES = frozenset({bool, int, str, bytes, UUID, date, datetime})
_PARAMETERS = 65_535  # the most that one statement can carry

Row = tuple[Any, ...]
Merge = Callable[[Row, Row], Sequence[Any]]


def keep_last(earlier: Row, later: Row) -> Row:
    """The merge rule "the last row of a key wins"."""
    return later


def in_lock_order(
    rows: Iterable[Sequence[Any]], *, key_width: int = 1, merge: Merge | None = None
) -> list[Row]:
    """Return the rows merged by their key and sorted by it.

    The first ``key_width`` values of a row are its key. Rows with the same key are combined, in
    the order of the input, by ``merge(earlier, later)``, which returns a row with that key;
    without ``merge`` a repeated key is a ``ValueError``.

    A key column holds one type in all rows: ``int``, ``str``, ``bytes``, ``bool``, ``UUID``,
    ``date`` or ``datetime`` (all with a time zone or all without). ``None`` never conflicts in a
    unique index, and ``float`` has values without an order, so both are refused with other types
    (``TypeError``). Keys are compared exactly. If the column takes ``"A"`` and ``"a"`` for one
    key, bring them to one form before this call.
    """
    if key_width < 1:
        raise ValueError("key_width must be at least 1")
    kinds: list[type] = []
    merged: dict[Row, Row] = {}
    for given in rows:
        row = tuple(given)
        key = row[:key_width]
        if len(key) < key_width:
            raise ValueError(f"a row of {len(row)} values has no key of {key_width}")
        if not kinds:
            kinds = [type(value) for value in key]
            if not _KEY_TYPES.issuperset(kinds):
                names = ", ".join(kind.__name__ for kind in kinds)
                raise TypeError(f"a key of these types has no dependable order: {names}")
        elif any(type(value) is not kind for value, kind in zip(key, kinds, strict=True)):
            raise TypeError(f"the key {key!r} has other types than the keys before it")
        earlier = merged.get(key)
        if earlier is not None:
            if merge is None:
                raise ValueError(f"the key {key!r} is in the batch twice and there is no rule")
            row = tuple(merge(earlier, row))
            if row[:key_width] != key:
                raise ValueError(f"the merge rule changed the key {key!r}")
        merged[key] = row
    return [merged[key] for key in sorted(merged)]


def _upsert_statement(table: str, columns: Sequence[str], key_width: int) -> sql.Composed:
    """``INSERT ... ON CONFLICT`` for one row; the key columns are the first ``key_width``."""
    changes = sql.SQL(", ").join(
        sql.SQL("{0} = EXCLUDED.{0}").format(sql.Identifier(name)) for name in columns[key_width:]
    )
    action = (
        sql.SQL("DO UPDATE SET {}").format(changes)
        if len(columns) > key_width
        else sql.SQL("DO NOTHING")
    )
    return sql.SQL("INSERT INTO {} ({}) VALUES ({}) ON CONFLICT ({}) {}").format(
        sql.Identifier(table),
        sql.SQL(", ").join(map(sql.Identifier, columns)),
        sql.SQL(", ").join(sql.Placeholder() * len(columns)),
        sql.SQL(", ").join(map(sql.Identifier, columns[:key_width])),
        action,
    )


def upsert_in_order(
    connection: psycopg.Connection[Any],
    table: str,
    key: Sequence[str],
    columns: Sequence[str],
    rows: Iterable[Sequence[Any]],
    *,
    merge: Merge | None = None,
) -> int:
    """Insert the rows, or set ``columns`` where the ``key`` exists, in the common lock order.

    A row holds the values of ``key`` and then of ``columns``. ``key`` names the columns of a
    unique index. With no ``columns`` existing rows are left alone. Rows are merged and ordered
    as by :func:`in_lock_order`, then sent as one prepared statement in one transaction, which
    psycopg pipelines. Returns how many rows were inserted or changed.

    Inside a transaction of the caller the block is a savepoint and the locks stay until that
    transaction ends. The order holds within one call only: a transaction that writes several
    batches can still meet another crosswise, so give all rows of a table to one call, and write
    several tables in the same sequence everywhere.

    Errors of the server go to the caller and nothing is written, among them
    ``psycopg.errors.DeadlockDetected`` when some other program uses another order.
    """
    names = [*key, *columns]
    if not key or len(set(names)) != len(names):
        raise ValueError("at least one key column, and no column twice")
    ordered = in_lock_order(rows, key_width=len(key), merge=merge)
    if any(len(row) != len(names) for row in ordered):
        raise ValueError(f"every row holds {len(names)} values")
    if not ordered:
        return 0
    statement = _upsert_statement(table, names, len(key))
    with connection.transaction(), connection.cursor() as cursor:
        cursor.executemany(statement, ordered)
        return cursor.rowcount


def _lock_statement(
    table: str, key: Sequence[str], first: Row, count: int, *, for_delete: bool
) -> sql.Composed:
    """``SELECT`` that locks ``count`` keys in order; ``first`` tells which columns hold text."""
    names = [sql.Identifier(name) for name in key]
    order = sql.SQL(", ").join(
        sql.SQL('{} COLLATE "C"').format(name) if isinstance(value, str) else name
        for name, value in zip(names, first, strict=True)
    )
    one = sql.SQL("({})").format(sql.SQL(", ").join(sql.Placeholder() * len(key)))
    return sql.SQL("SELECT {0} FROM {1} WHERE ({0}) IN ({2}) ORDER BY {3} FOR {4}").format(
        sql.SQL(", ").join(names),
        sql.Identifier(table),
        sql.SQL(", ").join([one] * count),
        order,
        sql.SQL("UPDATE" if for_delete else "NO KEY UPDATE"),
    )


def lock_in_order(
    connection: psycopg.Connection[Any],
    table: str,
    key: Sequence[str],
    keys: Iterable[Sequence[Any]],
    *,
    for_delete: bool = False,
) -> list[Row]:
    """Lock the rows with these keys in the common order, before a statement that writes them.

    A single ``UPDATE ... FROM`` or ``DELETE`` over many rows locks them in the order of its plan.
    Call this first, in the same transaction, and every row is taken in the order of
    :func:`upsert_in_order`. ``keys`` holds one tuple for each row; repeated ones count once.
    Returns the keys that were found and locked, in that order. A key with no row locks nothing,
    so a row that is inserted meanwhile is not covered.

    The lock is the one of an ``UPDATE`` that leaves the unique columns alone, which lets child
    rows be inserted. With ``for_delete=True`` it is the full ``FOR UPDATE``, for deletes and for
    changes of a unique column.

    Raises ``RuntimeError`` without an open transaction, because the locks would end with this
    statement.
    """
    if not key:
        raise ValueError("at least one key column")
    ordered = in_lock_order(keys, key_width=len(key), merge=keep_last)
    if any(len(row) != len(key) for row in ordered):
        raise ValueError(f"every key holds {len(key)} values")
    if connection.info.transaction_status == psycopg.pq.TransactionStatus.IDLE and (
        connection.autocommit
    ):
        raise RuntimeError("lock_in_order needs an open transaction")
    found: list[Row] = []
    size = _PARAMETERS // len(key)
    for start in range(0, len(ordered), size):
        part = ordered[start : start + size]
        statement = _lock_statement(table, key, part[0], len(part), for_delete=for_delete)
        cursor = connection.execute(statement, [value for row in part for value in row])
        found += [tuple(row) for row in cursor.fetchall()]
    return found
