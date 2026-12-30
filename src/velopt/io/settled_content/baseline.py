"""The usual way: wait a fixed time, then take what is there."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable


async def read_after_pause(
    read: Callable[[], Awaitable[str]],
    pause: float,
    *,
    sleep: Callable[[float], Awaitable[object]] = asyncio.sleep,
) -> str:
    """One reading after ``pause`` seconds. Nothing tells whether the page was finished."""
    await sleep(pause)
    return await read()
