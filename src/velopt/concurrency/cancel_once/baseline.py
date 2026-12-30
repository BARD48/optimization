"""The usual way: cancel in a loop until the task is gone."""

from __future__ import annotations

import asyncio
from typing import Any

from velopt.concurrency.cancel_once.optimized import Stopped


async def stop_task(
    task: asyncio.Task[Any], *, grace: float = 5.0, rounds: int = 2, poll: float = 0.05
) -> Stopped:
    """Cancel every ``poll`` seconds. A cleanup that takes longer than that is broken off."""
    loop = asyncio.get_running_loop()
    end = loop.time() + grace * rounds
    cancels = 0
    while not task.done() and loop.time() < end:
        task.cancel()
        cancels += 1
        await asyncio.sleep(poll)
    if not task.done():
        return Stopped(False, cancels)
    return Stopped(True, cancels, None if task.cancelled() else task.exception())
