"""The usual way: sort by index, then compare the indexes with what they should be."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from operator import itemgetter
from typing import Any, TypeVar

T = TypeVar("T")

_BY_INDEX: Callable[[Any], Any] = itemgetter("index")


def order_by_index(
    items: Sequence[T],
    *,
    index: Callable[[T], Any] = _BY_INDEX,
    count: int | None = None,
) -> list[T]:
    """Return the items sorted by index, after a check that none is missing or repeated."""
    if count is not None and len(items) != count:
        raise ValueError(f"expected {count} items, got {len(items)}")
    if any(type(index(item)) is not int for item in items):
        raise ValueError("an index is not an integer")
    ordered = sorted(items, key=index)
    for expected, item in enumerate(ordered):
        if index(item) != expected:
            raise ValueError(f"index {expected} is missing, or another one is repeated")
    return ordered
