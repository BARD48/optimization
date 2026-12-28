"""The usual way: report the length, and look through all items when somebody asks for ages."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Hashable
from typing import Generic, TypeVar

K = TypeVar("K", bound=Hashable)


class ScannedWaiting(Generic[K]):
    """Arrival times in a dictionary. ``len()`` is cheap; ``oldest`` compares all of them."""

    def __init__(self, *, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock, self._lock = clock, threading.Lock()
        self._since: dict[K, float] = {}

    def add(self, key: K) -> None:
        with self._lock:
            self._since[key] = self._clock()

    def remove(self, key: K) -> float | None:
        with self._lock:
            since = self._since.pop(key, None)
            return None if since is None else self._clock() - since

    def oldest(self) -> tuple[K, float] | None:
        with self._lock:
            if not self._since:
                return None
            key, since = min(self._since.items(), key=lambda item: item[1])
            return key, self._clock() - since

    def __len__(self) -> int:
        return len(self._since)
