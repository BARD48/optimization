"""The usual sampler: append to a list for as long as the process lives."""

from __future__ import annotations

import time
from collections.abc import Callable


class ListSampler:
    """Every sample stays in memory as a tuple of two numbers."""

    def __init__(
        self, read: Callable[[], float], *, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._read, self._clock = read, clock
        self.samples: list[tuple[float, float]] = []

    def sample(self) -> None:
        self.samples.append((self._clock(), self._read()))

    def add(self, at: float, value: float) -> None:
        self.samples.append((at, value))
