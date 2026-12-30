"""A cache with a budget for the size of its values.

A limit on the number of entries says nothing about memory when one value is a few bytes and the
next one is many megabytes. Here every value is weighed, and the sum of the weights never passes
the budget.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Callable, Hashable
from typing import Any, Generic, TypeVar

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


class WeightedCache(Generic[K, V]):
    """Least recently used values go first when the total weight would pass ``max_weight``.

    ``weigh(value)`` returns a whole number that is not negative, usually bytes; it is called once
    per stored value, outside the lock. ``max_entries`` adds a limit on the count, which keeps very
    small values from filling the cache with keys. Every method may be called from any thread.
    """

    def __init__(
        self, max_weight: int, *, weigh: Callable[[V], int], max_entries: int | None = None
    ) -> None:
        if max_weight < 1:
            raise ValueError("max_weight must be at least 1")
        if max_entries is not None and max_entries < 1:
            raise ValueError("max_entries must be at least 1")
        self._max_weight = max_weight
        self._max_entries = max_entries
        self._weigh = weigh
        # Re-entrant: dropping a value may run its finaliser, and that may use the cache.
        self._lock = threading.RLock()
        self._entries: OrderedDict[K, tuple[V, int]] = OrderedDict()
        self._weight = 0
        self._counts = {"hits": 0, "misses": 0, "evicted": 0, "too_heavy": 0}

    def get(self, key: K, default: Any = None) -> V | Any:
        """The value of ``key``, or ``default``."""
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                self._counts["misses"] += 1
                return default
            self._entries.move_to_end(key)
            self._counts["hits"] += 1
            return entry[0]

    def set(self, key: K, value: V) -> bool:
        """Store ``value``, or return ``False`` when it alone is over the budget.

        A value that is not stored still removes the old one of the same key, because that one is
        out of date. If ``weigh`` raises or returns a negative number, nothing changes.
        """
        weight = self._weigh(value)
        if weight < 0:
            raise ValueError(f"weigh returned {weight}; a weight is not negative")
        with self._lock:
            self._remove(key)
            if weight > self._max_weight:
                self._counts["too_heavy"] += 1
                return False
            # Room is made first, so that the total is never above the budget, not even briefly.
            while self._entries and (
                self._weight + weight > self._max_weight
                or (self._max_entries is not None and len(self._entries) >= self._max_entries)
            ):
                self._remove(next(iter(self._entries)))
                self._counts["evicted"] += 1
            self._entries[key] = (value, weight)
            self._weight += weight
            return True

    def pop(self, key: K, default: Any = None) -> V | Any:
        """Remove ``key`` and return its value, or ``default``. Not counted as a hit."""
        with self._lock:
            entry = self._remove(key)
            return default if entry is None else entry[0]

    def clear(self) -> None:
        """Forget every entry. The counters stay."""
        with self._lock:
            self._entries.clear()
            self._weight = 0

    def __len__(self) -> int:
        return len(self._entries)

    @property
    def weight(self) -> int:
        """The sum of the weights of all values held now."""
        return self._weight

    def stats(self) -> dict[str, int]:
        """Entries and weight now; hits, misses, evicted and too_heavy since the start."""
        with self._lock:
            return {"entries": len(self._entries), "weight": self._weight, **self._counts}

    def _remove(self, key: K) -> tuple[V, int] | None:
        entry = self._entries.pop(key, None)
        if entry is not None:
            self._weight -= entry[1]
        return entry
