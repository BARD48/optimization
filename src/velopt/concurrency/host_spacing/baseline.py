"""The usual way: one pause between any two requests, whoever they go to."""

from __future__ import annotations

import asyncio
from collections.abc import Hashable


class GlobalSpacing:
    """A lock with a sleep inside. The gap also holds for each single host, but at a high price."""

    def __init__(self, gap: float) -> None:
        self._gap = gap
        self._lock = asyncio.Lock()
        self._last = float("-inf")

    async def wait(self, key: Hashable) -> None:
        loop = asyncio.get_running_loop()
        async with self._lock:
            while (left := self._last + self._gap - loop.time()) > 0:
                await asyncio.sleep(left)
            self._last = loop.time()
