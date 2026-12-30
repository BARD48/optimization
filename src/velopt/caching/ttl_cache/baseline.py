"""The usual way: a dictionary with an expiry time next to each value."""

from __future__ import annotations

import time
from collections.abc import Callable, Hashable
from typing import Any, Generic, TypeVar

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


class DictCache(Generic[K, V]):
    """Expired values are not returned, but only removed when the same key is read again."""

    def __init__(self, ttl: float, *, clock: Callable[[], float] = time.monotonic) -> None:
        self._ttl = ttl
        self._clock = clock
        self._entries: dict[K, tuple[V, float]] = {}

    def get(self, key: K, default: Any = None) -> V | Any:
        entry = self._entries.get(key)
        if entry is None:
            return default
        if entry[1] <= self._clock():
            self._entries.pop(key, None)
            return default
        return entry[0]

    def set(self, key: K, value: V) -> None:
        self._entries[key] = (value, self._clock() + self._ttl)

    def __len__(self) -> int:
        return len(self._entries)
