"""Run an uncertain shortcut next to the full way.

Trying the shortcut first makes every miss slower by the time it took. Here both start together:
the shortcut's result is taken if a check accepts it, and otherwise the full way has lost no time.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

T = TypeVar("T")


class _NotAccepted(Exception):
    """The check turned the shortcut's result down."""


def _worked(task: asyncio.Task[Any]) -> bool:
    return task.done() and not task.cancelled() and task.exception() is None


async def _end(*tasks: asyncio.Task[Any]) -> None:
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


async def race_verified(
    cheap: Callable[[], Awaitable[T]],
    full: Callable[[], Awaitable[T]],
    verify: Callable[[T], bool],
) -> T:
    """Return the result of ``cheap()`` if ``verify`` accepts it in time, else that of ``full()``.

    Both start at once. ``verify`` is a quick, plain function; it decides alone whether a result of
    the shortcut may be used, and a result it did not accept is never returned. An error of
    ``cheap`` or ``verify`` counts as "not accepted". An error of ``full`` is raised only if the
    shortcut does not work either.

    The loser is cancelled, and its cleanup has ended when this function returns or raises.
    """

    async def shortcut() -> T:
        result = await cheap()
        if not verify(result):
            raise _NotAccepted
        return result

    async def whole() -> T:
        return await full()

    quick, sure = asyncio.create_task(shortcut()), asyncio.create_task(whole())
    try:
        while not _worked(quick):
            if _worked(sure) or (quick.done() and sure.done()):
                return sure.result()
            running = [task for task in (quick, sure) if not task.done()]
            await asyncio.wait(running, return_when=asyncio.FIRST_COMPLETED)
        return quick.result()
    finally:
        await _end(quick, sure)
