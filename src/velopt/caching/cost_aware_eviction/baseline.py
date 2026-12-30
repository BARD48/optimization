"""The usual way: the least recently used value goes, whatever it cost."""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Hashable
from typing import Any, Generic, TypeVar

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


class RecentCache(Generic[K, V]):
    """The same interface and the same limit for the total size. ``cost`` is not looked at."""

    def __init__(self, max_size: float) -> None:
        self._max_size = max_size
        self._lock = threading.RLock()
        self._entries: OrderedDict[K, tuple[V, float]] = OrderedDict()
        self.size = 0.0

    def get(self, key: K, default: Any = None) -> V | Any:
        with self._lock:
            if key not in self._entries:
                return default
            self._entries.move_to_end(key)
            return self._entries[key][0]

    def set(self, key: K, value: V, *, cost: float, size: float = 1) -> bool:
        with self._lock:
            if key in self._entries:
                self.size -= self._entries.pop(key)[1]
            if size > self._max_size:
                return False
            while self.size + size > self._max_size:
                self.size -= self._entries.popitem(last=False)[1][1]
            self._entries[key] = (value, size)
            self.size += size
            return True

    def __len__(self) -> int:
        return len(self._entries)
