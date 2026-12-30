"""The usual way: the same pause after every poll, whatever it found and whoever watches."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable


class FixedSchedule:
    def __init__(self, interval: float) -> None:
        self._interval = interval

    def after(self, found: bool) -> float:
        return self._interval


async def poll(check: Callable[[], Awaitable[bool]], interval: float) -> None:
    """Check, sleep, check, until cancelled."""
    while True:
        await check()
        await asyncio.sleep(interval)
