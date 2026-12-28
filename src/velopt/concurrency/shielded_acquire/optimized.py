"""Acquire and release that a cancellation cannot tear apart.

Taking a connection or a lease has several steps. A cancellation between "granted" and "handed
over" leaves a resource that nobody knows about, and one during the release leaves it taken. Here
both run to their end in a task of their own, and the cancellation continues afterwards.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any, TypeVar

T = TypeVar("T")


async def _to_its_end(
    work: Awaitable[T],
) -> tuple[asyncio.Future[T], asyncio.CancelledError | None]:
    """Run ``work`` until it has ended. Our own cancellation is returned instead of raised."""
    task = asyncio.ensure_future(work)
    held_back = None
    while not task.done():
        try:
            await asyncio.wait({task})
        except asyncio.CancelledError as error:
            held_back = error
    return task, held_back


def _failure(task: asyncio.Future[Any]) -> BaseException | None:
    return None if task.cancelled() else task.exception()


@asynccontextmanager
async def acquire_safely(
    acquire: Callable[[], Awaitable[T]], release: Callable[[T], Awaitable[object]]
) -> AsyncIterator[T]:
    """``async with acquire_safely(pool.get, pool.put) as connection: ...``

    ``acquire()`` is called once and always runs to its end. If the caller was cancelled
    meanwhile, what was granted goes back through ``release`` and the cancellation continues; the
    body does not run. ``release(resource)`` runs to its end as well, whatever happens and however
    often the caller is cancelled.

    An error of ``acquire`` or ``release`` is raised as it is. If there is also a cancellation, the
    cancellation is raised, with an error of ``release`` as its cause. Both functions run in tasks
    of their own, so a limit on how long they may take belongs inside them.
    """
    granted, cancelled = await _to_its_end(acquire())
    if cancelled is not None:
        problem = None
        if not granted.cancelled() and granted.exception() is None:
            given_back, _ = await _to_its_end(release(granted.result()))
            problem = _failure(given_back)
        raise cancelled from problem
    resource = granted.result()
    try:
        yield resource
    finally:
        given_back, cancelled = await _to_its_end(release(resource))
        if cancelled is not None:
            raise cancelled from _failure(given_back)
        given_back.result()
