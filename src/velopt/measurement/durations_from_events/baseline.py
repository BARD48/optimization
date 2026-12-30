"""The usual way: remember the start in memory and take the difference at the end."""

from __future__ import annotations

from collections.abc import Hashable


class MemoryTimer:
    """One per process. What it has not finished when the process ends is lost without a trace."""

    def __init__(self) -> None:
        self._started: dict[Hashable, float] = {}
        self.durations: list[tuple[Hashable, float]] = []

    def start(self, key: Hashable, at: float) -> None:
        self._started[key] = at

    def end(self, key: Hashable, at: float) -> None:
        start = self._started.pop(key, None)
        if start is not None:
            self.durations.append((key, at - start))
