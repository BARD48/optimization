"""The usual way: one counter for everybody who waits."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from threading import Lock


class OneCounter:
    """Whoever waits is pressure, also the work that the pressure is meant to slow down."""

    def __init__(self) -> None:
        self._lock = Lock()
        self.awaited = 0

    @contextmanager
    def waiting(self, *, awaited: bool | None = None) -> Iterator[None]:
        with self._lock:
            self.awaited += 1
        try:
            yield
        finally:
            with self._lock:
                self.awaited -= 1
