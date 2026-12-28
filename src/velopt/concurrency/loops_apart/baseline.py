"""The usual way: every serving process starts the loops in its own event loop."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping


async def loops_inside(
    loops: Mapping[str, tuple[float, Callable[[], Awaitable[object]]]],
    stop: asyncio.Event,
    *,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> None:
    """Each process that calls this runs every round itself."""

    async def one(interval: float, step: Callable[[], Awaitable[object]]) -> None:
        while not stop.is_set():
            await step()
            await sleep(interval)

    async with asyncio.TaskGroup() as group:
        for interval, step in loops.values():
            group.create_task(one(interval, step))
