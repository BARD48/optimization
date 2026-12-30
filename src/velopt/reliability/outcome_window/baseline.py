"""The usual way: two counters since the start, and one threshold."""

from __future__ import annotations

import threading

from velopt.reliability.outcome_window.optimized import Health


class TotalCounters:
    """Failing while the share of failures since the start is at or above ``fail_at``."""

    def __init__(self, *, fail_at: float = 0.5) -> None:
        self._fail_at = fail_at
        self._lock = threading.Lock()
        self._seen = self._failures = 0
        self._health = Health.HEALTHY

    def record(self, ok: bool) -> Health | None:
        with self._lock:
            self._seen += 1
            self._failures += not ok
            bad = self._failures / self._seen >= self._fail_at
            health = Health.FAILING if bad else Health.HEALTHY
            if health is self._health:
                return None
            self._health = health
            return health

    @property
    def health(self) -> Health:
        return self._health
