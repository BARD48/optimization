"""Pages that take a while to load and a while to read; the reader stops after two thirds."""

from __future__ import annotations

import asyncio
import random
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.prefetch_one import baseline, optimized


@dataclass(frozen=True)
class Outcome:
    read: list[int]
    seconds: float
    loaded: int
    most_waiting: int


Reader = Callable[[AsyncIterator[int]], AbstractAsyncContextManager[Any]]


def _read(reader: Reader) -> Callable[[int], Outcome]:
    async def work(count: int) -> Outcome:
        pick, now = random.Random(count), asyncio.get_running_loop().time
        times = [(pick.uniform(0.5, 1.5), pick.uniform(0.5, 1.5)) for _ in range(count)]
        read: list[int] = []
        loaded = most_waiting = 0
        started = now()

        async def pages() -> AsyncIterator[int]:
            nonlocal loaded, most_waiting
            for number, (load, _) in enumerate(times):
                await asyncio.sleep(load)
                loaded += 1
                most_waiting = max(most_waiting, loaded - len(read))
                yield number * 7

        async with reader(pages()) as items:
            async for page in items:
                await asyncio.sleep(times[len(read)][1])
                read.append(page)
                if len(read) >= count * 2 // 3:
                    break
        return Outcome(read, now() - started, loaded, most_waiting)

    return lambda count: run_virtual(work(count))


SUITE = Suite(
    technique="concurrency.prefetch_one",
    variants=(
        Variant("one by one", _read(baseline.one_by_one)),
        Variant("all ahead", _read(baseline.all_ahead)),
        Variant("one ahead", _read(optimized.prefetch)),
    ),
    datasets={"small": lambda: 90, "medium": lambda: 900, "large": lambda: 4500},
    equivalent=lambda expected, result: expected.read == result.read,
    observe=lambda outcome: {
        "simulated_s": outcome.seconds,
        "loaded": outcome.loaded,
        "most_waiting": outcome.most_waiting,
    },
    time_is_secondary=True,
    notes="most_waiting counts the pages in memory that were not read yet, the current one too",
)
