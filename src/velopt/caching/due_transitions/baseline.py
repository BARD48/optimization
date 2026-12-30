"""The usual way that is right: look at every date again, each time."""

from __future__ import annotations

import time
from collections.abc import Callable, Hashable, Iterable
from typing import Generic, TypeVar

from velopt.caching.due_transitions.optimized import Transition

I = TypeVar("I", bound=Hashable)  # noqa: E741


class ScanningClock(Generic[I]):
    """The same interface: a job that compares all dates of all items with the time."""

    def __init__(
        self,
        on_due: Callable[[list[Transition[I]], float], object],
        *,
        position: float | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._on_due = on_due
        self._clock = clock
        self.position = clock() if position is None else position
        self._dates: dict[I, frozenset[float]] = {}

    def schedule(self, item: I, dates: Iterable[float | None]) -> None:
        self._dates[item] = frozenset(date for date in dates if date is not None)

    def remove(self, item: I) -> None:
        self._dates.pop(item, None)

    def tick(self) -> int:
        now = self._clock()
        due = [
            Transition(item, date)
            for item, dates in self._dates.items()
            for date in dates
            if self.position < date <= now
        ]
        if due:
            due.sort(key=lambda transition: transition.at)
            self._on_due(due, now)
            self.position = now
        return len(due)
