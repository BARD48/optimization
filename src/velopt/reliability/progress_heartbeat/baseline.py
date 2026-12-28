"""The usual way: a job that runs longer than a fixed time is dead."""

from __future__ import annotations

import time
from collections.abc import Callable


class FixedTimeout:
    def __init__(self, limit: float, *, clock: Callable[[], float] = time.monotonic) -> None:
        self._limit, self._clock = limit, clock
        self._started: dict[str, float] = {}

    def start(self, job: str) -> None:
        self._started[job] = self._clock()

    def finish(self, job: str) -> None:
        self._started.pop(job, None)

    def is_dead(self, job: str) -> bool:
        started = self._started.get(job)
        return started is not None and self._clock() - started >= self._limit
