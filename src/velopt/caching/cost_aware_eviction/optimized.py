"""Throw away what is cheap to make again before what is expensive.

The value of an entry is what it saves: how often it is used, times the cost of making it, for each
unit of space it takes. A clock that rises with every eviction makes the value of unused entries
fall behind, so that nothing stays for ever because it was expensive once.
"""

from __future__ import annotations

import heapq
import math
import threading
from collections.abc import Hashable
from typing import Any, Generic, TypeVar

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


class _Entry(Generic[V]):
    __slots__ = ("cost", "priority", "serial", "size", "uses", "value")

    def __init__(self, value: V, cost: float, size: float) -> None:
        self.value, self.cost, self.size = value, cost, size
        self.uses, self.priority, self.serial = 0, 0.0, 0


class CostCache(Generic[K, V]):
    """Values with a total size of at most ``max_size``; the least worthy ones go first.

    The priority of an entry is ``clock + uses * cost / size``, computed anew at each use. The
    clock stands at the priority of the last entry that was evicted. Among equal priorities the
    entry that was used longest ago goes first. Costs and sizes may have any unit, as long as all
    entries have the same one. Thread-safe.
    """

    def __init__(self, max_size: float) -> None:
        if not (max_size > 0 and math.isfinite(max_size)):
            raise ValueError("max_size must be a finite number above 0")
        self._max_size = max_size
        self._lock = threading.RLock()
        self._entries: dict[K, _Entry[V]] = {}
        # Each use adds a new item; one whose serial is not that of its entry is no longer valid.
        self._heap: list[tuple[float, int, K]] = []
        self._clock = 0.0
        self._serial = 0
        self._size = 0.0
        self._counts = {"hits": 0, "misses": 0, "evicted": 0, "too_large": 0}

    def get(self, key: K, default: Any = None) -> V | Any:
        """The value of ``key``, or ``default``."""
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                self._counts["misses"] += 1
                return default
            self._counts["hits"] += 1
            self._touch(key, entry)
            return entry.value

    def set(self, key: K, value: V, *, cost: float, size: float = 1) -> bool:
        """Store ``value``, which took ``cost`` to make. ``False`` if it is larger than the cache.

        Entries make room for it until it fits. A value that is not stored still removes the old
        one of the same key, because that one is out of date. ``ValueError`` for a negative cost, a
        size that is not above 0, or numbers that are not finite; then nothing changes.
        """
        if not (0 <= cost < math.inf and 0 < size < math.inf):
            raise ValueError(f"cost must be 0 or more and size above 0, not {cost} and {size}")
        with self._lock:
            before = self._remove(key)
            if size > self._max_size:
                self._counts["too_large"] += 1
                return False
            while self._entries and self._size + size > self._max_size:
                self._evict()
            entry = _Entry(value, cost, size)
            entry.uses = 0 if before is None else before.uses
            self._entries[key] = entry
            self._size += size
            self._touch(key, entry)
            return True

    def pop(self, key: K, default: Any = None) -> V | Any:
        """Remove ``key`` and return its value, or ``default``."""
        with self._lock:
            entry = self._remove(key)
            return default if entry is None else entry.value

    def __len__(self) -> int:
        return len(self._entries)

    def __contains__(self, key: object) -> bool:
        """Whether ``key`` is stored; does not count as a use."""
        return key in self._entries

    @property
    def size(self) -> float:
        """The sizes of all values held now, added up."""
        return self._size

    def stats(self) -> dict[str, int]:
        """Entries now; hits, misses, evicted and too large since the start."""
        with self._lock:
            return {"entries": len(self._entries), **self._counts}

    def _touch(self, key: K, entry: _Entry[V]) -> None:
        entry.uses += 1
        self._serial += 1
        entry.serial = self._serial
        entry.priority = self._clock + entry.uses * entry.cost / entry.size
        heapq.heappush(self._heap, (entry.priority, entry.serial, key))
        if len(self._heap) > 2 * len(self._entries) + 64:
            self._heap = [(e.priority, e.serial, k) for k, e in self._entries.items()]
            heapq.heapify(self._heap)

    def _evict(self) -> None:
        while True:
            priority, serial, key = heapq.heappop(self._heap)
            entry = self._entries.get(key)
            if entry is not None and entry.serial == serial:
                self._clock = priority
                self._remove(key)
                self._counts["evicted"] += 1
                return

    def _remove(self, key: K) -> _Entry[V] | None:
        entry = self._entries.pop(key, None)
        if entry is not None:
            self._size = self._size - entry.size if self._entries else 0.0
        return entry
