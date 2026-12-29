"""The usual way: merge what must be merged and write in the order of the input."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

import psycopg

from velopt.database.ordered_writes.optimized import Merge, Row, _upsert_statement


def as_given(rows: Iterable[Sequence[Any]], *, key_width: int, merge: Merge) -> list[Row]:
    """One row for each key, in the order in which the keys first appear."""
    merged: dict[Row, Row] = {}
    for given in rows:
        row = tuple(given)
        key = row[:key_width]
        merged[key] = tuple(merge(merged[key], row)) if key in merged else row
    return list(merged.values())


def upsert_as_given(
    connection: psycopg.Connection[Any],
    table: str,
    key: Sequence[str],
    columns: Sequence[str],
    rows: Iterable[Sequence[Any]],
    *,
    merge: Merge,
) -> int:
    """Correct for one writer. Two with overlapping keys can deadlock."""
    ordered = as_given(rows, key_width=len(key), merge=merge)
    if not ordered:
        return 0
    statement = _upsert_statement(table, [*key, *columns], len(key))
    with connection.transaction(), connection.cursor() as cursor:
        cursor.executemany(statement, ordered)
        return cursor.rowcount
