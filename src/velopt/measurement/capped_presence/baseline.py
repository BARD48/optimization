"""The usual way: remember every user and when he was last seen."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable


class PresenceSet:
    """Exact for the last ``window`` seconds, and a list of all users since the start."""

    def __init__(
        self, window: float = 300.0, *, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._window, self._clock, self._lock = window, clock, threading.Lock()
        self.last_seen: dict[str | bytes, float] = {}

    def seen(self, identity: str | bytes) -> None:
        with self._lock:
            self.last_seen[identity] = self._clock()

    def count(self) -> int:
        with self._lock:
            since = self._clock() - self._window
            return sum(moment > since for moment in self.last_seen.values())
