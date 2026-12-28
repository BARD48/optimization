"""``gather`` with a limit: a few calls at a time, and none left running after a failure.

``asyncio.gather`` starts everything at once, and when one call fails it raises while the others go
on in the background, unwatched. Here a few tasks share one iterator: each takes the next item when
it is done with the last one.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Iterable, Sized
from typing import Any, TypeVar

T = TypeVar("T")
R = TypeVar("R")


async def gather_limited(
    work: Callable[[T], Awaitable[R]], items: Iterable[T], *, limit: int
) -> list[R]:
    """``[await work(item) for item in items]``, with up to ``limit`` calls at the same time.

    Results are in the order of ``items``. An item is taken from ``items``, and its call made, only
    when one of the ``limit`` places is free, so the input may be a generator of any length.

    The first failure stops the rest: no further item is started, the running calls are cancelled
    and waited for, and the failure is raised as itself. Cancelling this call does the same and
    raises one ``CancelledError``. No task outlives the call.
    """
    if limit < 1:
        raise ValueError("limit must be at least 1")
    results: list[Any] = []
    numbered = enumerate(items)
    stopped = False

    async def take_turns() -> None:
        nonlocal stopped
        try:
            while not stopped:
                number, item = next(numbered, (-1, None))
                if number < 0:
                    return
                results.append(None)  # keeps the place; others may finish first
                results[number] = await work(item)  # type: ignore[arg-type]
        except BaseException:
            stopped = True  # at once: the tasks are cancelled only a turn of the loop later
            raise

    count = min(limit, len(items)) if isinstance(items, Sized) else limit
    tasks = [asyncio.create_task(take_turns()) for _ in range(count)]
    try:
        waiting = set(tasks)
        while waiting:
            done, waiting = await asyncio.wait(waiting, return_when=asyncio.FIRST_COMPLETED)
            for task in tasks:
                if task in done:
                    task.result()
    finally:
        for task in tasks:
            task.cancel()
        # A gathering waits for all of its tasks even if this call is cancelled once more.
        await asyncio.gather(*tasks, return_exceptions=True)
    return results
