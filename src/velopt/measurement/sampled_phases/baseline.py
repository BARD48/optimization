"""The usual way: time every phase of every call."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager


class PhaseTimer:
    """``seconds`` and ``counts`` per name, for calls (``search``) and phases (``parse``)."""

    def __init__(self, *, clock: Callable[[], float] = time.perf_counter) -> None:
        self._clock, self._lock = clock, threading.Lock()
        self.seconds: dict[str, float] = {}
        self.counts: dict[str, int] = {}

    @contextmanager
    def call(self, name: str) -> Iterator[None]:
        start = self._clock()
        try:
            yield
        finally:
            seconds = self._clock() - start
            with self._lock:
                self.seconds[name] = self.seconds.get(name, 0.0) + seconds
                self.counts[name] = self.counts.get(name, 0) + 1

    #: A phase is timed in the same way.
    phase = call
