"""Remember that something does not exist, without mistaking a failure for absence.

A cache of found values never helps for a key that has none: each request for it goes to the
source. Here the absence is an entry too, with a lifetime and a limit of its own, because it can
end at any moment and because anybody can ask for any number of keys that do not exist.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Hashable
from typing import Generic, TypeVar

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


class Absent(LookupError):
    """Raised by a loader: the source was asked, and there is no such thing."""


class NegativeCache(Generic[K, V]):
    """Found values for ``ttl`` seconds, absences for ``absent_ttl`` seconds, both bounded.

    Only :class:`Absent` counts as absence. Any other exception of a loader, a timeout for example,
    reaches the caller and is not remembered. Thread-safe; loaders run outside the lock, so two
    callers that miss at the same time both load.
    """

    def __init__(
        self,
        *,
        ttl: float,
        absent_ttl: float,
        max_entries: int = 10_000,
        max_absent: int = 10_000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not (ttl > 0 and absent_ttl > 0):
            raise ValueError("ttl and absent_ttl must be above 0")
        if max_entries < 1 or max_absent < 1:
            raise ValueError("max_entries and max_absent must be at least 1")
        self._ttl = ttl
        self._absent_ttl = absent_ttl
        self._max_entries = max_entries
        self._max_absent = max_absent
        self._clock = clock
        self._lock = threading.RLock()
        self._values: OrderedDict[K, tuple[V, float]] = OrderedDict()
        self._absent: OrderedDict[K, float] = OrderedDict()
        # Loads that are running, per key. A write takes the key out, and so tells them that what
        # they have read is older than what is stored now.
        self._loading: dict[K, set[object]] = {}
        self._counts = {"hits": 0, "absent_hits": 0, "loads": 0}

    def get(self, key: K, load: Callable[[], V]) -> V:
        """The value of ``key``, from here or from ``load()``.

        Raises :class:`Absent` if it does not exist, and whatever else ``load`` raises.
        """
        with self._lock:
            now = self._clock()
            entry = self._values.get(key)
            if entry is not None:
                if now < entry[1]:
                    self._values.move_to_end(key)
                    self._counts["hits"] += 1
                    return entry[0]
                del self._values[key]
            deadline = self._absent.get(key)
            if deadline is not None:
                if now < deadline:
                    self._counts["absent_hits"] += 1
                    raise Absent(key)
                del self._absent[key]
            self._counts["loads"] += 1
            mark = object()
            self._loading.setdefault(key, set()).add(mark)
        try:
            value = load()
        except Absent:
            with self._lock:
                if self._ended(key, mark):
                    self._absent[key] = self._clock() + self._absent_ttl
                    self._absent.move_to_end(key)
                    if len(self._absent) > self._max_absent:
                        self._absent.popitem(last=False)
            raise
        except BaseException:
            with self._lock:
                self._ended(key, mark)
            raise
        with self._lock:
            if self._ended(key, mark):
                self._store(key, value)
        return value

    def set(self, key: K, value: V) -> None:
        """Store a value that was just created or changed. This ends its absence at once."""
        with self._lock:
            self._loading.pop(key, None)
            self._store(key, value)

    def forget(self, key: K) -> None:
        """Remember nothing about ``key``, neither a value nor an absence."""
        with self._lock:
            self._loading.pop(key, None)
            self._values.pop(key, None)
            self._absent.pop(key, None)

    def stats(self) -> dict[str, int]:
        """Entries of both kinds now; hits, absent_hits and loads since the start."""
        with self._lock:
            return {"values": len(self._values), "absent": len(self._absent), **self._counts}

    def _store(self, key: K, value: V) -> None:
        self._absent.pop(key, None)
        self._values[key] = (value, self._clock() + self._ttl)
        self._values.move_to_end(key)
        if len(self._values) > self._max_entries:
            self._values.popitem(last=False)

    def _ended(self, key: K, mark: object) -> bool:
        """Take a load off the list; ``True`` if nothing was written for its key meanwhile."""
        running = self._loading.get(key)
        if running is None or mark not in running:
            return False
        running.discard(mark)
        if not running:
            del self._loading[key]
        return True
