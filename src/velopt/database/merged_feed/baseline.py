"""The usual way: page by offset, reading every source from the start each time."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

#: ``fetch(filters, after, limit, descending)`` gives rows ``(time, key, value)`` in order.
Fetch = Callable[[Mapping[str, Any], None, int, bool], Sequence[tuple[Any, Any, Any]]]


def fetch_page(
    sources: Mapping[str, Fetch],
    filters: Mapping[str, Any],
    *,
    number: int,
    size: int,
    descending: bool = True,
) -> list[tuple[str, Any, Any, Any]]:
    """Page ``number``, from 0, as ``(source, time, key, value)``.

    Right while nothing is written: a new entry in front shifts all later pages. Every source is
    asked for all rows up to the end of the page.
    """
    end = (number + 1) * size
    rows = [
        (name, *row)
        for name, fetch in sources.items()
        for row in fetch(filters, None, end, descending)
    ]
    rows.sort(key=lambda row: (row[1], row[0], row[2]), reverse=descending)
    return rows[number * size : end]
