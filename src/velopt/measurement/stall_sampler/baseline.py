"""The usual way: a callback that is late tells that the loop stood still, and nothing more."""

from __future__ import annotations

import asyncio
import time


class LateCallback:
    """Adds up how late a repeated callback was."""

    def __init__(self, interval: float = 0.02) -> None:
        self.interval, self.stalled, self._due = interval, 0.0, 0.0
        self._next: asyncio.TimerHandle | None = None

    def _beat(self) -> None:
        now = time.perf_counter()
        self.stalled += max(0.0, now - self._due)
        self._due = now + self.interval
        self._next = asyncio.get_running_loop().call_later(self.interval, self._beat)

    async def __aenter__(self) -> LateCallback:
        self._due = time.perf_counter()
        self._beat()
        return self

    async def __aexit__(self, *error: object) -> None:
        if self._next is not None:
            self._next.cancel()
        self.stalled += max(0.0, time.perf_counter() - self._due)
