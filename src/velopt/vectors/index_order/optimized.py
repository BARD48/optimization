"""Bring numbered items into order by putting each one at its place, instead of sorting them."""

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
    """Return the items in the order of their indexes, which must be exactly ``0 .. n - 1``.

    ``index`` gets the index of an item; by default it is ``item["index"]``. ``count`` is the number
    of items expected, if the caller knows it: without it, items missing at the end cannot be
    noticed when none of the others is out of range.

    Raises ``ValueError`` if an index is not an ``int`` (``True`` and ``1.0`` are not), is negative
    or too large, or is met twice, and if the number of items is not ``count``. With ``n`` items,
    ``n`` different indexes below ``n`` leave none out, so a missing one is always reported too: as
    another one that is repeated or out of range. Errors of ``index`` itself pass through.

    The items are not copied or changed. Pure and safe in threads.
    """
    size = len(items)
    if count is not None and size != count:
        raise ValueError(f"expected {count} items, got {size}")
    empty: Any = object()
    placed: list[Any] = [empty] * size
    for position, item in enumerate(items):
        at = index(item)
        if type(at) is not int:
            raise ValueError(f"item {position}: the index {at!r} is not an integer")
        if not 0 <= at < size:
            raise ValueError(f"item {position}: the index {at} is not in 0 .. {size - 1}")
        if placed[at] is not empty:
            raise ValueError(f"item {position}: the index {at} was there before")
        placed[at] = item
    return placed
