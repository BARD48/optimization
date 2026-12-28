"""Start every slow input as soon as what it needs is there, and await it where it is used.

A scope owns the inputs. When it ends, by whatever way, those that are still running are cancelled
and waited for, and no error stays unseen.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Coroutine
from contextlib import asynccontextmanager
from typing import Any, TypeVar

T = TypeVar("T")
D = TypeVar("D")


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
        if not task.cancelled():
            task.exception()  # looked at, so that the loop does not report it as unseen
    if held_back is not None:
        raise held_back


class EarlyInputs:
    """The inputs of one scope. Made by :func:`start_early`."""

    def __init__(self) -> None:
        self._tasks: list[asyncio.Task[Any]] = []
        self._open = True
        #: The errors of optional inputs, in the order in which they happened.
        self.dropped: list[BaseException] = []

    def start(self, work: Coroutine[Any, Any, T]) -> asyncio.Task[T]:
        """Start ``work`` now. Await the returned task where the result is needed.

        An error is raised there, and only there. If nobody awaits the input, it is dropped
        together with its error when the scope ends. ``RuntimeError`` after the scope has ended.
        """
        if not self._open:
            work.close()
            raise RuntimeError("the scope of these inputs has ended")
        task = asyncio.get_running_loop().create_task(work)
        self._tasks.append(task)
        return task

    def optional(self, work: Coroutine[Any, Any, T], default: D) -> asyncio.Future[T | D]:
        """Like :meth:`start`, but an error gives ``default`` and is noted in ``dropped``."""
        task = self.start(work)
        outcome: asyncio.Future[T | D] = task.get_loop().create_future()

        def settle(task: asyncio.Task[T]) -> None:
            error = None if task.cancelled() else task.exception()
            if error is not None:
                self.dropped.append(error)
            if not outcome.done():
                failed = task.cancelled() or error is not None
                outcome.set_result(default if failed else task.result())

        task.add_done_callback(settle)
        return outcome


@asynccontextmanager
async def start_early() -> AsyncIterator[EarlyInputs]:
    """``async with start_early() as early:`` and inside it ``early.start(...)``.

    Leaving the block cancels the inputs that are still running and waits until they have ended,
    also if the block was left by an error or a cancellation.
    """
    inputs = EarlyInputs()
    try:
        yield inputs
    finally:
        inputs._open = False
        await _end(inputs._tasks)
