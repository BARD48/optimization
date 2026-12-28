"""Send the same request again when the answer is late, and take whichever comes first."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

T = TypeVar("T")


def _worked(task: asyncio.Task[Any]) -> bool:
    return task.done() and not task.cancelled() and task.exception() is None


async def _end(tasks: list[asyncio.Task[Any]]) -> None:
    """Cancel each task once and wait for its cleanup; then a cancellation of our own continues."""
    held_back = None
    for task in tasks:
        task.cancel()
    while left := [task for task in tasks if not task.done()]:
        try:
            await asyncio.wait(left)
        except asyncio.CancelledError as error:
            held_back = error
    for task in tasks:
        _worked(task)  # looks at the error, so that the loop does not report it as unseen
    if held_back is not None:
        raise held_back


async def hedged_request(send: Callable[[], Awaitable[T]], *, delay: float) -> T:
    """Return the first result of ``send()``, called again if there is none after ``delay`` s.

    ``send`` must be safe to run twice. If the first request fails before ``delay``, its error is
    raised at once: this is a hedge against slowness and no retry. After that, an error counts
    only if the other request fails too; the error of the first one is raised then.

    The loser is cancelled and has ended when this returns, also if the caller is cancelled.
    """
    if delay < 0:
        raise ValueError("delay must not be negative")

    async def request() -> T:
        return await send()

    tasks = [asyncio.create_task(request())]
    try:
        await asyncio.wait(tasks, timeout=delay)
        if not tasks[0].done():
            tasks.append(asyncio.create_task(request()))
        while running := [task for task in tasks if not task.done()]:
            if any(_worked(task) for task in tasks):
                break
            await asyncio.wait(running, return_when=asyncio.FIRST_COMPLETED)
        return next((task for task in tasks if _worked(task)), tasks[0]).result()
    finally:
        await _end(tasks)
