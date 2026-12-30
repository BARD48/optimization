"""The usual way: cache what was found; ask the source again for everything else."""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Hashable
from typing import Generic, TypeVar

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


class HitsOnlyCache(Generic[K, V]):
    """The same interface; an exception of the loader is never remembered."""

    def __init__(
        self,
        *,
        ttl: float,
        max_entries: int = 10_000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ttl = ttl
        self._max_entries = max_entries
        self._clock = clock
        self._lock = threading.RLock()
        self._values: OrderedDict[K, tuple[V, float]] = OrderedDict()

    def get(self, key: K, load: Callable[[], V]) -> V:
        with self._lock:
            entry = self._values.get(key)
            if entry is not None and self._clock() < entry[1]:
                self._values.move_to_end(key)
                return entry[0]
        value = load()
        self.set(key, value)
        return value

    def set(self, key: K, value: V) -> None:
        with self._lock:
            self._values[key] = (value, self._clock() + self._ttl)
            self._values.move_to_end(key)
            if len(self._values) > self._max_entries:
                self._values.popitem(last=False)
