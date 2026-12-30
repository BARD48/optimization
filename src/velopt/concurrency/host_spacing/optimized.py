"""A minimal pause between two uses of the same key, for tasks and for threads.

A caller takes the next free moment of its key, which is one look into a table under a lock, and
then waits for that moment outside the lock. So nobody waits for a key that is not its own.
"""

from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Callable, Hashable


class PerKeySpacing:
    """Keeps the uses of each key at least ``gap`` seconds apart.

    Tasks call :meth:`wait`, threads :meth:`wait_blocking`; both may share one object. Callers of
    one key go in the order in which they asked. Keys whose pause is over are forgotten.
    """

    def __init__(self, gap: float, *, clock: Callable[[], float] = time.monotonic) -> None:
        if gap <= 0:
            raise ValueError("gap must be positive")
        self._gap = gap
        self._clock = clock
        self._lock = threading.Lock()
        self._free_at: dict[Hashable, float] = {}
        self._tidy_at = 256

    def __len__(self) -> int:
        """How many keys are remembered."""
        return len(self._free_at)

    def reserve(self, key: Hashable) -> float:
        """Take the next free moment of ``key`` and return it, in the time of ``clock``."""
        with self._lock:
            now = self._clock()
            at = max(now, self._free_at.get(key, now))
            if key not in self._free_at and len(self._free_at) >= self._tidy_at:
                # A key that is free now is the same as one never seen.
                self._free_at = {k: free for k, free in self._free_at.items() if free > now}
                self._tidy_at = max(256, 2 * len(self._free_at))
            self._free_at[key] = at + self._gap
            return at

    def _give_back(self, key: Hashable, at: float) -> None:
        """Undo a reservation if it is still the last one of its key."""
        with self._lock:
            if self._free_at.get(key) == at + self._gap:
                self._free_at[key] = at

    async def wait(self, key: Hashable) -> None:
        """Return when ``key`` may be used. A cancelled wait gives its moment back if it can."""
        at = self.reserve(key)
        try:
            while (left := at - self._clock()) > 0:
                await asyncio.sleep(left)
        except asyncio.CancelledError:
            self._give_back(key, at)
            raise

    def wait_blocking(self, key: Hashable) -> None:
        """The same for a thread. Never call it on an event loop."""
        at = self.reserve(key)
        while (left := at - self._clock()) > 0:
            time.sleep(left)
