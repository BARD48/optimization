"""The usual way: an alarm for searches that find nothing at all."""

from __future__ import annotations

import threading


class EmptyCounter:
    """Counts the searches and the empty ones. Three results instead of ten go unnoticed."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.searches = self.empty = 0

    def record(self, asked: int, returned: int) -> None:
        with self._lock:
            self.searches += 1
            self.empty += returned == 0 < asked
