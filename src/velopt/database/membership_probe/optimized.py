"""The best visible rows of a ranking, by asking about one candidate at a time.

A search returns candidates, best first, and the reader may see some of them. Loading everything
the reader may see, perhaps a hundred thousand keys, answers questions nobody asked. Ten good hits
need little more than ten lookups.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from typing import Any


def _quoted(name: str) -> str:
    """The name in quotes. Anything but a plain name is refused, so no SQL can hide in it."""
    if not name.isidentifier():
        raise ValueError(f"not a plain table or column name: {name!r}")
    return f'"{name}"'


def visible_top(
    connection: sqlite3.Connection,
    ranking: Iterable[Any],
    grants: str,
    *,
    reader_column: str,
    item_column: str,
    reader: Any,
    limit: int,
) -> list[Any]:
    """The first ``limit`` keys of ``ranking`` for which ``grants`` has a row for ``reader``.

    ``ranking`` holds keys, best first, and may be a generator; no key is taken from it after the
    last one that was needed. The order is kept. ``None`` as a key or reader is never granted.

    Each key costs one lookup, so ``grants`` needs an index that starts with ``reader_column`` and
    ``item_column``, in any order. Every lookup sees the rights as they are at that moment; open a
    transaction around the call if all must be from the same one.

    Raises ``ValueError`` for a bad name or a negative limit.
    """
    if limit < 0:
        raise ValueError("limit must not be negative")
    source = _quoted(grants)
    granted = (
        f"SELECT 1 FROM {source} WHERE {source}.{_quoted(reader_column)} = ? "
        f"AND {source}.{_quoted(item_column)} = ? LIMIT 1"
    )
    found: list[Any] = []
    if limit == 0:
        return found
    cursor = connection.cursor()
    cursor.row_factory = None
    for key in ranking:
        if cursor.execute(granted, (reader, key)).fetchone():
            found.append(key)
            if len(found) == limit:
                break
    return found
