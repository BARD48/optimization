"""The newest N rows with their details: choose first, open afterwards.

Which rows win is decided by a few narrow columns. Joining the details and carrying long texts is
needed for the winners only, so it happens after the cut.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping, Sequence
from typing import Any


def _quoted(name: str) -> str:
    """The name in quotes. Anything but a plain name is refused, so no SQL can hide in it."""
    if not name.isidentifier():
        raise ValueError(f"not a plain table or column name: {name!r}")
    return f'"{name}"'


def newest_with_details(
    connection: sqlite3.Connection,
    items: str,
    details: str,
    *,
    key: str,
    item_key: str,
    order_by: str,
    columns: Sequence[str],
    detail_columns: Sequence[str],
    limit: int,
    where: str = "1 = 1",
    parameters: Mapping[str, Any] | None = None,
    required: bool = False,
) -> list[Any]:
    """The ``limit`` rows of ``items`` with the highest ``order_by``, joined to their details.

    ``key`` is the unique key of ``items``; it breaks ties, the higher key first, so the choice is
    the same every time. NULL in ``order_by`` comes last. ``item_key`` is the column of
    ``details`` that refers to ``key``; an item has at most one row there. An item without one gets
    ``None`` for the detail columns or, with ``required=True``, is left out before the cut, so that
    the result is still full.

    ``where`` is a condition over ``items`` alone, SQL written in the program and never text from a
    user; it may name values as ``:name``, given in ``parameters``. Every filter must stand there:
    dropping rows from the result afterwards would return too few.

    Raises ``ValueError`` for a bad name, no columns or a negative limit.
    """
    if limit < 0:
        raise ValueError("limit must not be negative")
    if not columns:
        raise ValueError("at least one column of the items")
    items_, details_, key_, item_key_ = map(_quoted, (items, details, key, item_key))
    order = _quoted(order_by)
    shown = [f"i.{_quoted(c)}" for c in columns] + [f"d.{_quoted(c)}" for c in detail_columns]
    present = f"EXISTS (SELECT 1 FROM {details_} AS e WHERE e.{item_key_} = {items_}.{key_})"
    sql = f"""
        WITH chosen AS (
            SELECT {items_}.{key_} AS item, {items_}.{order} AS place FROM {items_}
            WHERE ({where}) AND {present if required else "1 = 1"}
            ORDER BY place DESC, item DESC LIMIT :velopt_limit
        )
        SELECT {", ".join(shown)}
        FROM chosen
        CROSS JOIN {items_} AS i ON i.{key_} = chosen.item
        LEFT JOIN {details_} AS d ON d.{item_key_} = i.{key_}
        ORDER BY chosen.place DESC, chosen.item DESC
    """
    return connection.execute(sql, {**(parameters or {}), "velopt_limit": limit}).fetchall()
