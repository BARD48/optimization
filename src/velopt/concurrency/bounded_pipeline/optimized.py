"""Producer, workers and consumer on one event loop, with a limit on what is between them.

Without a limit a fast producer turns the queue into the place where the whole input lives. Here an
item is read from the source only when there is a place for it, so the slowest part sets the pace,
and the first failure takes the whole pipeline down in an orderly way.
"""

from __future__ import annotations

import asyncio
from collections.abc import (
    AsyncGenerator,
    AsyncIterable,
    AsyncIterator,
    Awaitable,
    Callable,
    Generator,
    Iterable,
    Iterator,
)
from dataclasses import dataclass
from inspect import isawaitable
from typing import Any, TypeVar, cast

T = TypeVar("T")
R = TypeVar("R")

_END: Any = object()


@dataclass(frozen=True)
class PipelineStats:
    """What one run did. ``peak_open`` counts items read from the source and not yet delivered."""

    items: int
    peak_queued: int
    peak_open: int


async def run_pipeline(
    source: AsyncIterable[T] | Iterable[T],
    work: Callable[[T], Awaitable[R]],
    deliver: Callable[[R], Awaitable[None] | None],
    *,
    workers: int = 4,
    max_queued: int = 8,
    ordered: bool = True,
) -> PipelineStats:
    """Read ``source``, run ``work`` on each item with ``workers`` tasks, ``deliver`` each result.

    ``deliver`` is a plain or an async function and never runs twice at the same time. Results come
    in the order of the source, or with ``ordered=False`` as they get ready. At most
    ``workers + max_queued`` items are between source and ``deliver``, also when one slow item
    holds back finished ones.

    The first failure, of any part, cancels the rest, waits for it, closes ``source`` if it is a
    generator, and is raised as itself. Cancelling the call does the same. No task outlives it.
    """
    if workers < 1 or max_queued < 1:
        raise ValueError("workers and max_queued must be at least 1")
    items: AsyncIterator[T] | Iterator[T]
    items = aiter(source) if isinstance(source, AsyncIterable) else iter(source)
    jobs: asyncio.Queue[tuple[int, T]] = asyncio.Queue(max_queued)
    places = asyncio.Semaphore(workers + max_queued)
    delivering = asyncio.Lock()
    finished: dict[int, R] = {}
    read = delivered = peak_queued = peak_open = 0

    async def produce() -> None:
        nonlocal read, peak_queued, peak_open
        while True:
            await places.acquire()  # first a place, then an item to put there
            if isinstance(items, AsyncIterator):
                item = await anext(items, _END)
            else:
                item = next(items, _END)
            if item is _END:
                break
            read += 1
            peak_open = max(peak_open, read - delivered)
            await jobs.put((read - 1, item))
            peak_queued = max(peak_queued, jobs.qsize())
        for _ in range(workers):
            await jobs.put(cast("tuple[int, T]", _END))  # the mark that ends a worker

    async def consume() -> None:
        while (job := await jobs.get()) is not _END:
            number, item = job
            result = await work(item)
            async with delivering:
                if not ordered:
                    await hand_over(result)
                    continue
                finished[number] = result
                while delivered in finished:
                    await hand_over(finished.pop(delivered))

    async def hand_over(result: R) -> None:
        nonlocal delivered
        answer = deliver(result)
        if isawaitable(answer):
            await answer
        delivered += 1
        places.release()

    tasks = [
        asyncio.create_task(part) for part in (produce(), *(consume() for _ in range(workers)))
    ]
    try:
        waiting = set(tasks)
        while waiting:
            done, waiting = await asyncio.wait(waiting, return_when=asyncio.FIRST_COMPLETED)
            for task in tasks:
                if task in done:
                    task.result()
    finally:
        try:
            for task in tasks:
                task.cancel()
            # A gathering waits for all of its tasks even if this call is cancelled once more.
            await asyncio.gather(*tasks, return_exceptions=True)
        finally:
            if isinstance(items, AsyncGenerator):
                await items.aclose()
            elif isinstance(items, Generator):
                items.close()
    return PipelineStats(read, peak_queued, peak_open)
