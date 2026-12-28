"""The usual way: one up when an object is made, one down when somebody closes it."""

from __future__ import annotations

import threading


class HandGauge:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._count = 0

    def opened(self) -> None:
        with self._lock:
            self._count += 1

    def closed(self) -> None:
        with self._lock:
            self._count -= 1

    @property
    def count(self) -> int:
        return self._count
