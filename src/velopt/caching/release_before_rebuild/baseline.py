"""The usual way: build the new object, then swap it in for the old one."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Hashable
from typing import Generic, TypeVar

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


class SwappedSnapshot(Generic[K, V]):
    """The old object stays in place until the new one is ready."""

    def __init__(
        self,
        build: Callable[[K], V],
        *,
        max_age: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._build = build
        self._max_age = max_age
        self._clock = clock
        self._lock = threading.Lock()
        self._held: dict[K, tuple[V, float]] = {}

    def get(self, key: K) -> V:
        with self._lock:
            held = self._held.get(key)
            if held is None or self._clock() >= held[1]:
                began = self._clock()
                held = (self._build(key), began + self._max_age)
                self._held[key] = held
            return held[0]
