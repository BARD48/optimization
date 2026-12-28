"""Pages by position in the order, not by number of rows to skip.

``OFFSET 100000`` makes the database walk over 100,000 rows to throw them away, and a row that is
inserted in front shifts all later pages by one. "The next rows after this one" is found through
the index at any depth, and a new row cannot shift it.
"""

from __future__ import annotations

import base64
import binascii
import json
import sqlite3
import zlib
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any


class CursorError(ValueError):
    """The cursor is damaged, or was made for another list."""


@dataclass(frozen=True)
class Page:
    """Rows, and cursors to the pages around them; ``None`` where there is nothing more."""

    rows: list[tuple[Any, ...]]
    next: str | None
    previous: str | None


def _quoted(name: str) -> str:
    """The name in quotes. Anything but a plain name is refused, so no SQL can hide in it."""
    if not name.isidentifier():
        raise ValueError(f"not a plain table or column name: {name!r}")
    return f'"{name}"'


def _encode(listing: int, backwards: bool, place: tuple[Any, Any]) -> str:
    try:
        text = json.dumps([listing, backwards, *place])
    except TypeError:
        raise ValueError("order and key columns may hold numbers, text and NULL only") from None
    return base64.urlsafe_b64encode(text.encode()).decode()


def _decode(cursor: str, listing: int) -> tuple[bool, tuple[Any, Any]]:
    try:
        made_for, backwards, order, key = json.loads(base64.b64decode(cursor, b"-_", validate=True))
    except (binascii.Error, ValueError, TypeError, RecursionError):
        raise CursorError("the cursor cannot be read") from None
    if made_for != listing or not isinstance(backwards, bool):
        raise CursorError("the cursor belongs to another list")
    if not isinstance(order, int | float | str | None) or not isinstance(key, int | float | str):
        raise CursorError("the cursor cannot be read")
    return backwards, (order, key)


def _ranges(order: str, key: str, place: tuple[Any, Any] | None, descending: bool) -> list[str]:
    """Conditions for the rows after ``place``. Each is one range of the index (order, key).

    SQLite sorts NULL below everything. A comparison with NULL is never true, so rows with NULL
    in the order column need conditions of their own.
    """
    if place is None:
        return ["1 = 1"]
    if place[0] is None:
        same = f"{order} IS NULL AND {key} {'<' if descending else '>'} :key"
        return [same] if descending else [same, f"{order} IS NOT NULL"]
    if descending:
        return [f"({order}, {key}) < (:order, :key)", f"{order} IS NULL"]
    return [f"({order}, {key}) > (:order, :key)"]


def fetch_page(
    connection: sqlite3.Connection,
    table: str,
    columns: Sequence[str],
    *,
    order_by: str,
    key: str,
    size: int,
    descending: bool = False,
    cursor: str | None = None,
    where: str = "1 = 1",
    parameters: Mapping[str, Any] | None = None,
) -> Page:
    """One page of ``table`` in the order of ``order_by`` and then ``key``.

    ``key`` must be unique; it gives rows with equal ``order_by`` a fixed place. Without ``cursor``
    this is the first page; ``Page.next`` and ``Page.previous`` lead on from there. A cursor is
    text for the reader's URL: it names a place in the order, not a row, so it stays valid when that
    row is deleted. It is not signed, but it only holds values to compare with, no SQL.

    ``where`` filters the rows; it is SQL written in the program, and must stay the same from page
    to page. Values go in as ``:name`` through ``parameters``; ``order``, ``key`` and ``size`` are
    taken. An index on ``(order_by, key)`` makes each page as cheap as the first.

    Raises :class:`CursorError` for a cursor that is damaged or was made for another table, order
    or direction, and ``ValueError`` for other bad arguments.
    """
    if size < 1:
        raise ValueError("size must be at least 1")
    source, order_, key_ = (
        _quoted(table),
        *(f"{_quoted(table)}.{_quoted(n)}" for n in (order_by, key)),
    )
    shown = ", ".join([order_, key_, *(f"{source}.{_quoted(name)}" for name in columns)])
    listing = zlib.crc32(json.dumps([table, order_by, key, descending]).encode())
    backwards, place = (False, None) if cursor is None else _decode(cursor, listing)

    down = descending != backwards
    parts = (
        f"SELECT {shown} FROM {source} WHERE ({where}) AND {condition}"
        for condition in _ranges(order_, key_, place, down)
    )
    way = "DESC" if down else "ASC"
    values = {**(parameters or {}), "size": size + 1}
    if place is not None:
        values.update(zip(("order", "key"), place, strict=True))
    reader = connection.cursor()
    reader.row_factory = None
    found = reader.execute(
        f"{' UNION ALL '.join(parts)} ORDER BY 1 {way}, 2 {way} LIMIT :size", values
    ).fetchall()
    more, found = len(found) > size, found[:size]
    if backwards:
        found.reverse()
    if not found:
        return Page([], None, None)
    # One row more than asked for tells whether the way goes on. The way back exists by origin.
    behind, ahead = (more, True) if backwards else (cursor is not None, more)
    return Page(
        rows=[row[2:] for row in found],
        next=_encode(listing, False, found[-1][:2]) if ahead else None,
        previous=_encode(listing, True, found[0][:2]) if behind else None,
    )


def iter_keyset(
    connection: sqlite3.Connection,
    table: str,
    columns: Sequence[str],
    *,
    order_by: str,
    key: str,
    size: int = 500,
    descending: bool = False,
    where: str = "1 = 1",
    parameters: Mapping[str, Any] | None = None,
) -> Iterator[tuple[Any, ...]]:
    """All rows of the list, fetched page by page with a short query for each.

    Rows that exist during the whole walk and do not change their place come exactly once, whatever
    is inserted or deleted in the meantime. Nothing stays open between two pages.
    """
    cursor = None
    while True:
        page = fetch_page(
            connection,
            table,
            columns,
            order_by=order_by,
            key=key,
            size=size,
            descending=descending,
            cursor=cursor,
            where=where,
            parameters=parameters,
        )
        yield from page.rows
        if page.next is None:
            return
        cursor = page.next
