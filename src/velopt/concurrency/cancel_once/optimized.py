"""Stop a task and let it finish its cleanup.

``Task.cancel()`` raises ``CancelledError`` where the task waits. If that is inside a ``finally``
block, because the task is already cleaning up, a second call breaks the cleanup off. So one call
is made, and a second one only after the task had its time.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Stopped:
    """How stopping a task went."""

    #: ``False``: the task ignored every request and is still running.
    ended: bool
    #: How often it was cancelled here. 0 when it had already ended or was being cancelled.
    cancels: int
    #: What the task failed with, if it ended with an error other than its cancellation.
    error: BaseException | None = None


def _failure(task: asyncio.Task[Any]) -> BaseException | None:
    """Also marks the error as seen, so that the loop does not report it later."""
    return None if task.cancelled() else task.exception()


async def stop_task(task: asyncio.Task[Any], *, grace: float = 5.0, rounds: int = 2) -> Stopped:
    """Cancel ``task``, wait until it has ended, and say how it went. Never raises its error.

    Each of the ``rounds`` cancels once and then waits up to ``grace`` seconds. A task that is
    already being cancelled by somebody else gets its first ``grace`` without another request.

    If the caller is cancelled meanwhile, the cancellation is held back until the task has ended
    or the rounds are used up, and then raised; a note on it says so if the task is still running.

    Raises ``ValueError`` for a wrong argument or when a task tries to stop itself.
    """
    if grace <= 0 or rounds < 1:
        raise ValueError("grace must be positive and rounds at least 1")
    if task is asyncio.current_task():
        raise ValueError("a task cannot stop itself and wait for it")
    loop = asyncio.get_running_loop()
    cancels = 0
    held_back: asyncio.CancelledError | None = None
    for number in range(rounds):
        if task.done():
            break
        if number or not task.cancelling():
            task.cancel()
            cancels += 1
        end = loop.time() + grace
        while not task.done() and (left := end - loop.time()) > 0:
            try:
                await asyncio.wait({task}, timeout=left)
            except asyncio.CancelledError as error:
                held_back = error
    ended = task.done()
    if not ended:
        task.add_done_callback(_failure)
    if held_back is not None:
        if not ended:
            held_back.add_note(f"{task.get_name()} still runs after {cancels} cancellations")
        raise held_back
    return Stopped(ended, cancels, _failure(task) if ended else None)
