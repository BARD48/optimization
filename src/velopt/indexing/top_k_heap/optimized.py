"""The first k of a sorted order without sorting, or even keeping, the rest."""

from __future__ import annotations

import heapq
from collections.abc import Callable, Iterable, Sized
from itertools import islice
from typing import Any, TypeVar

T = TypeVar("T")

#: If k is more than this share of a known number of items, a full sort is quicker than a heap.
SORT_SHARE = 1 / 64


class _Entry:
    """An item in the heap. ``a < b`` means that a is worse than b, so the worst is on top.

    Only ``<`` is used on the values, as in ``sorted``. Tuples would ask for ``==`` as well, and
    items that define only an order would lose their place among equals.
    """

    __slots__ = ("item", "order", "value")

    def __init__(self, value: Any, order: int, item: Any) -> None:
        self.value, self.order, self.item = value, order, item

    def __lt__(self, other: _Entry) -> bool:
        if other.value < self.value:
            return True
        return not self.value < other.value and self.order > other.order


class _ReverseEntry(_Entry):
    __slots__ = ()

    def __lt__(self, other: _Entry) -> bool:
        if self.value < other.value:
            return True
        return not other.value < self.value and self.order > other.order


def top_k(
    items: Iterable[T],
    k: int,
    *,
    key: Callable[[T], Any] | None = None,
    reverse: bool = False,
) -> list[T]:
    """The same list as ``sorted(items, key=key, reverse=reverse)[:k]`` for ``k >= 0``.

    Items that compare equal keep their order, also with ``reverse=True``. ``items`` may be a
    stream; only the best ``k`` seen so far are held. ``key`` is called once per item. Raises
    ``ValueError`` for a negative ``k``.
    """
    if k < 0:
        raise ValueError("k must not be negative")
    if k == 0:
        return []
    if isinstance(items, Sized) and k > len(items) * SORT_SHARE:
        return sorted(items, key=key, reverse=reverse)[:k]  # type: ignore[type-var, arg-type]

    entry = _ReverseEntry if reverse else _Entry
    stream = iter(items)
    heap = [
        entry(item if key is None else key(item), order, item)
        for order, item in enumerate(islice(stream, k))
    ]
    if heap:
        heapq.heapify(heap)
        worst = heap[0].value
        for order, item in enumerate(stream, k):
            value = item if key is None else key(item)
            # A later item that is only as good as the worst one does not get in.
            if (worst < value) if reverse else (value < worst):
                heapq.heapreplace(heap, entry(value, order, item))
                worst = heap[0].value
        heap.sort(reverse=True)
    return [kept.item for kept in heap]
