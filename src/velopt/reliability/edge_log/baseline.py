"""The usual way: whoever meets the bad state logs it."""

from __future__ import annotations

import time
from collections.abc import Callable

from velopt.reliability.edge_log.optimized import EdgeEvent


class LogEach:
    """One event for every report."""

    def __init__(
        self,
        emit: Callable[[EdgeEvent], object],
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._emit, self._clock = emit, clock

    def degraded(self, key: str, detail: str = "") -> bool:
        self._emit(EdgeEvent(key, "degraded", 1, 1, 0.0, detail))
        return True

    def recovered(self, key: str) -> bool:
        """Nothing is remembered, so nobody can tell that this success is news."""
        return False
