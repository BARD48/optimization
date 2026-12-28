"""The usual way: every new value gets in, and the least recently used one goes."""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Hashable
from typing import Any, Generic, TypeVar

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


class RecencyCache(Generic[K, V]):
    """The same interface as the cache that looks at frequencies."""

    def __init__(self, max_entries: int) -> None:
        self._max_entries = max_entries
        self._lock = threading.RLock()
        self._entries: OrderedDict[K, V] = OrderedDict()
        self._counts = {"hits": 0, "misses": 0}

    def get(self, key: K, default: Any = None) -> V | Any:
        with self._lock:
            if key not in self._entries:
                self._counts["misses"] += 1
                return default
            self._entries.move_to_end(key)
            self._counts["hits"] += 1
            return self._entries[key]

    def set(self, key: K, value: V) -> None:
        with self._lock:
            self._entries[key] = value
            self._entries.move_to_end(key)
            if len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)

    def __len__(self) -> int:
        return len(self._entries)

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {"entries": len(self), **self._counts}
