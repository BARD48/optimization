"""The usual ways: one timer around everything, or one sum for each part."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager


class OneTimer:
    """Knows how long the whole took. The parts leave no trace."""

    def __init__(self, clock: Callable[[], float] = time.perf_counter) -> None:
        self._clock, self._began = clock, clock()
        self.parts: dict[str, float] = {}

    @contextmanager
    def stage(self, name: str, *, waiting: bool = False) -> Iterator[None]:
        yield

    def elapsed(self) -> float:
        return self._clock() - self._began


class SummedParts(OneTimer):
    """Adds up the spans of each part, whether they ran one after another or side by side."""

    @contextmanager
    def stage(self, name: str, *, waiting: bool = False) -> Iterator[None]:
        start = self._clock()
        try:
            yield
        finally:
            self.parts[name] = self.parts.get(name, 0.0) + self._clock() - start
