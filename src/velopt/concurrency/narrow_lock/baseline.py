"""The usual way: one lock around the whole of "look it up, or compute it"."""

from __future__ import annotations

from collections.abc import Callable, Hashable
from threading import Lock
from typing import Generic, TypeVar

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


class KeyedStore(Generic[K, V]):
    """Correct, and never computes twice, but only one caller at a time gets anything done."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._values: dict[K, V] = {}

    def __len__(self) -> int:
        return len(self._values)

    def get(self, key: K, compute: Callable[[K], V]) -> V:
        with self._lock:
            if key not in self._values:
                self._values[key] = compute(key)
            return self._values[key]

    def discard(self, key: K) -> None:
        with self._lock:
            self._values.pop(key, None)
