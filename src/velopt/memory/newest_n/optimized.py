"""The newest N items of each key, bounded when they come in and not when they are read."""

from __future__ import annotations

import heapq
import threading
from collections import OrderedDict
from collections.abc import Hashable
from typing import Any, Generic, TypeVar

V = TypeVar("V")


class NewestN(Generic[V]):
    """Holds at most ``limit`` items for each key, and at most ``max_keys`` keys.

    "Newest" is decided by the time ``at`` that comes with an item, so items may arrive late or in
    any order. Of items with the same time, the one that arrived last is the newest; if you never
    give a time, the order of arrival alone decides. When there are too many keys, the key that
    has not received anything for the longest time is dropped with its items.

    Safe to use from several threads.
    """

    def __init__(self, limit: int, *, max_keys: int | None = None) -> None:
        if limit < 1 or (max_keys is not None and max_keys < 1):
            raise ValueError("limit and max_keys must be at least 1")
        self._limit = limit
        self._max_keys = max_keys
        # For each key a heap of (at, arrival, item) with the oldest first. The arrival number is
        # unique, so items themselves are never compared.
        self._items: OrderedDict[Hashable, list[tuple[Any, int, V]]] = OrderedDict()
        self._arrivals = 0
        self._lock = threading.Lock()

    def add(self, key: Hashable, item: V, at: Any = 0) -> None:
        """Take an item. It is forgotten at once if ``limit`` newer ones of its key are known.

        ``at`` is a number, or anything else that can be ordered; use one kind for each key.
        """
        with self._lock:
            self._arrivals += 1
            entry = (at, self._arrivals, item)
            held = self._items.get(key)
            if held is None:
                self._items[key] = [entry]
                if self._max_keys is not None and len(self._items) > self._max_keys:
                    self._items.popitem(last=False)
                return
            newer = entry > held[0]  # refuses a time of another kind before anything has changed
            if len(held) < self._limit:
                heapq.heappush(held, entry)
            elif newer:
                heapq.heapreplace(held, entry)
            self._items.move_to_end(key)

    def newest(self, key: Hashable) -> list[V]:
        """The items of ``key``, newest first; an empty list for an unknown key."""
        with self._lock:
            held = list(self._items.get(key, ()))
        return [item for _, _, item in sorted(held, key=lambda entry: entry[:2], reverse=True)]

    def keys(self) -> list[Hashable]:
        """The known keys; the one that has waited longest for an item comes first."""
        with self._lock:
            return list(self._items)

    def __len__(self) -> int:
        """The number of items held for all keys together."""
        with self._lock:
            return sum(map(len, self._items.values()))
