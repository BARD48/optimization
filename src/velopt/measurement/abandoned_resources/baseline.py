"""The usual way: report every resource that has been held longer than a limit."""

from __future__ import annotations

import time
from collections.abc import Callable


class HeldTooLong:
    """Knows how long each resource has been held, not by whom or what became of them."""

    def __init__(self, limit: float, clock: Callable[[], float] = time.monotonic) -> None:
        self._limit, self._clock = limit, clock
        self._since: dict[object, float] = {}

    def taken(self, resource: object) -> None:
        self._since[resource] = self._clock()

    def released(self, resource: object) -> None:
        self._since.pop(resource, None)

    def overdue(self) -> list[object]:
        now = self._clock()
        return [item for item, since in self._since.items() if now - since >= self._limit]
