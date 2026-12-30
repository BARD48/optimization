"""The usual way: a queue without a limit, workers, and ``gather`` around all of them."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterable, Awaitable, Callable
from inspect import isawaitable
from typing import Any, TypeVar

from velopt.concurrency.bounded_pipeline.optimized import PipelineStats

T = TypeVar("T")
R = TypeVar("R")

_END: Any = object()


async def run_pipeline(
    source: AsyncIterable[T],
    work: Callable[[T], Awaitable[R]],
    deliver: Callable[[R], Awaitable[None] | None],
    *,
    workers: int = 4,
) -> PipelineStats:
    """Read as fast as the source gives, keep every result, deliver them in order at the end."""
    jobs: asyncio.Queue[tuple[int, T]] = asyncio.Queue()
    results: dict[int, R] = {}
    read = peak_queued = 0

    async def produce() -> None:
        nonlocal read, peak_queued
        async for item in source:
            jobs.put_nowait((read, item))
            read += 1
            peak_queued = max(peak_queued, jobs.qsize())
        for _ in range(workers):
            jobs.put_nowait(_END)

    async def consume() -> None:
        while (job := await jobs.get()) is not _END:
            number, item = job
            results[number] = await work(item)

    await asyncio.gather(produce(), *(consume() for _ in range(workers)))
    for number in range(read):
        answer = deliver(results[number])
        if isawaitable(answer):
            await answer
    return PipelineStats(read, peak_queued, read)
