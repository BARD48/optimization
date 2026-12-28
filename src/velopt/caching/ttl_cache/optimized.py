"""A cache that cannot grow without limit and never returns an entry past its lifetime.

A dictionary with an expiry time next to each value still grows: an entry that nobody asks for
again is never looked at, so it is never removed. Here the number of entries is bounded, and a heap
of deadlines finds expired ones without walking through the whole cache.
"""

from __future__ import annotations

import heapq
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Hashable
from typing import Any, Generic, TypeVar

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


class TTLCache(Generic[K, V]):
    """At most ``max_entries`` values, each for at most ``ttl`` seconds.

    When a new key finds the cache full, expired entries go first, then the one that was not used
    for the longest time. ``clock`` must never run backwards; the default is monotonic. Every method
    may be called from any thread. No method awaits or blocks on anything but a short lock, so the
    cache can also be used from a coroutine.
    """

    def __init__(
        self, max_entries: int, ttl: float, *, clock: Callable[[], float] = time.monotonic
    ) -> None:
        if max_entries < 1:
            raise ValueError("max_entries must be at least 1")
        if not ttl > 0:
            raise ValueError("ttl must be above 0")
        self._max_entries = max_entries
        self._ttl = ttl
        self._clock = clock
        # Re-entrant: dropping a value may run its finaliser, and that may use the cache.
        self._lock = threading.RLock()
        self._entries: OrderedDict[K, tuple[V, float, int]] = OrderedDict()
        # (deadline, number, key); a number that is no longer in the entry marks a stale item.
        self._deadlines: list[tuple[float, int, K]] = []
        self._number = 0
        self._counts = {"hits": 0, "misses": 0, "expired": 0, "evicted": 0}

    def get(self, key: K, default: Any = None) -> V | Any:
        """The live value of ``key``, or ``default``.

        ``None`` can be stored like any other value: pass a ``default`` of your own to tell a
        stored ``None`` from a miss.
        """
        with self._lock:
            entry = self._entries.get(key)
            if entry is not None and entry[1] <= self._clock():
                del self._entries[key]
                self._counts["expired"] += 1
                entry = None
            if entry is None:
                self._counts["misses"] += 1
                return default
            self._entries.move_to_end(key)
            self._counts["hits"] += 1
            return entry[0]

    def set(self, key: K, value: V, *, ttl: float | None = None) -> None:
        """Store ``value``, for ``ttl`` seconds if given. Replacing a value starts its time anew."""
        lifetime = self._ttl if ttl is None else ttl
        if not lifetime > 0:
            raise ValueError("ttl must be above 0")
        with self._lock:
            now = self._clock()
            self._number += 1
            self._entries[key] = (value, now + lifetime, self._number)
            self._entries.move_to_end(key)
            heapq.heappush(self._deadlines, (now + lifetime, self._number, key))
            if len(self._entries) > self._max_entries:
                self._drop_expired(now)
                if len(self._entries) > self._max_entries:
                    self._entries.popitem(last=False)
                    self._counts["evicted"] += 1
            if len(self._deadlines) > 2 * self._max_entries + 16:
                self._deadlines = [(e[1], e[2], k) for k, e in self._entries.items()]
                heapq.heapify(self._deadlines)

    def pop(self, key: K, default: Any = None) -> V | Any:
        """Remove ``key`` and return its live value, or ``default``. Not counted as a hit."""
        with self._lock:
            entry = self._entries.pop(key, None)
            return default if entry is None or entry[1] <= self._clock() else entry[0]

    def clear(self) -> None:
        """Forget every entry. The counters stay."""
        with self._lock:
            self._entries.clear()
            self._deadlines.clear()

    def __len__(self) -> int:
        """Number of entries that have not expired."""
        with self._lock:
            self._drop_expired(self._clock())
            return len(self._entries)

    def stats(self) -> dict[str, int]:
        """Counts since the cache was made: hits, misses, expired, evicted; and entries now."""
        with self._lock:
            return {"entries": len(self), **self._counts}

    def _drop_expired(self, now: float) -> None:
        while self._deadlines and self._deadlines[0][0] <= now:
            _, number, key = heapq.heappop(self._deadlines)
            entry = self._entries.get(key)
            if entry is not None and entry[2] == number:
                del self._entries[key]
                self._counts["expired"] += 1
