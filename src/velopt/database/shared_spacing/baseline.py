"""The usual way: every process remembers when it called the target last."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable

from velopt.database.shared_spacing.optimized import Slot


class LocalSpacing:
    """Keeps the distance between the calls of one process. It knows nothing of the others."""

    def __init__(self, *, clock: Callable[[], float] = time.time) -> None:
        self._clock = clock
        self._next: dict[str, float] = {}
        self._lock = threading.Lock()

    def claim_slot(
        self, target: str, distance: float, *, longest_wait: float = 60.0
    ) -> Slot | None:
        with self._lock:
            now = self._clock()
            at = max(self._next.get(target, now), now)
            if at - now > longest_wait:
                return None
            self._next[target] = at + distance
            return Slot(at, at - now)
