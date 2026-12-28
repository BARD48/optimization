"""Health from the last N outcomes.

A single failure says little, and a total since the start hides a bad phase behind a good past.
This window looks at the most recent outcomes only, waits for a minimum sample, and uses two
thresholds, so that a share of failures near one of them does not switch the status to and fro.
"""

from __future__ import annotations

import enum
import threading
from dataclasses import dataclass


class Health(enum.Enum):
    HEALTHY = "healthy"
    FAILING = "failing"


@dataclass(frozen=True, slots=True)
class WindowState:
    """One consistent look at a window."""

    health: Health
    seen: int
    failures: int
    changes: int

    @property
    def failure_share(self) -> float:
        return self.failures / self.seen if self.seen else 0.0


class OutcomeWindow:
    """The last ``size`` outcomes and the health they stand for.

    The status becomes ``FAILING`` when the share of failures reaches ``fail_at`` and ``HEALTHY``
    again when it falls to ``recover_at``. Neither happens with fewer than ``minimum`` outcomes in
    the window. ``record`` costs O(1) for any size. All methods may be called from any thread.
    """

    def __init__(
        self, size: int = 50, *, minimum: int = 10, fail_at: float = 0.5, recover_at: float = 0.2
    ) -> None:
        if not 1 <= minimum <= size:
            raise ValueError("minimum must be between 1 and size")
        if not 0 <= recover_at < fail_at <= 1:
            raise ValueError("thresholds must satisfy 0 <= recover_at < fail_at <= 1")
        self._size, self._minimum = size, minimum
        self._fail_at, self._recover_at = fail_at, recover_at
        self._lock = threading.Lock()
        self._changes = 0
        self._clear()

    def _clear(self) -> None:
        self._ring = bytearray(self._size)  # 1 = failure
        self._next = self._seen = self._failures = 0
        self._health = Health.HEALTHY

    def record(self, ok: bool) -> Health | None:
        """Add one outcome. Returns the new health if exactly this outcome changed it."""
        failed = not ok
        with self._lock:
            # Slots that were never used hold 0, so there is nothing to take off for them.
            self._failures += failed - self._ring[self._next]
            self._ring[self._next] = failed
            self._next = (self._next + 1) % self._size
            self._seen = min(self._seen + 1, self._size)
            if self._seen < self._minimum:
                return None
            share = self._failures / self._seen
            if self._health is Health.HEALTHY and share >= self._fail_at:
                self._health = Health.FAILING
            elif self._health is Health.FAILING and share <= self._recover_at:
                self._health = Health.HEALTHY
            else:
                return None
            self._changes += 1
            return self._health

    @property
    def health(self) -> Health:
        return self._health

    def state(self) -> WindowState:
        with self._lock:
            return WindowState(self._health, self._seen, self._failures, self._changes)

    def reset(self) -> None:
        """Forget all outcomes, as after a restart of what is watched. Not counted as a change."""
        with self._lock:
            self._clear()
