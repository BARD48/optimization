"""Read, wait, write on many keys: one global lock against a lock for each key."""

from __future__ import annotations

import asyncio
import random
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.concurrency.keyed_lock import baseline, optimized

THREADS = 8


@dataclass(frozen=True)
class Work:
    #: One entry for each update: the key it changes. Low keys are more popular.
    updates: list[int]
    seconds: float


def _work(count: int, keys: int, seconds: float) -> Work:
    pick = random.Random(count)
    weights = [1 / (rank + 1) ** 0.5 for rank in range(keys)]
    return Work(pick.choices(range(keys), weights, k=count), seconds)


def _threads(make: Callable[[], Any]) -> Callable[[Work], dict[int, int]]:
    def run(work: Work) -> dict[int, int]:
        locks, totals = make(), dict.fromkeys(work.updates, 0)

        def update(key: int) -> None:
            with locks.hold(key):
                before = totals[key]
                time.sleep(work.seconds)
                totals[key] = before + 1

        with ThreadPoolExecutor(THREADS) as pool:
            list(pool.map(update, work.updates))
        return totals

    return run


def _tasks(make: Callable[[], Any]) -> Callable[[Work], dict[int, int]]:
    async def main(work: Work) -> dict[int, int]:
        locks, totals = make(), dict.fromkeys(work.updates, 0)

        async def update(key: int) -> None:
            async with locks.hold(key):
                before = totals[key]
                await asyncio.to_thread(time.sleep, work.seconds)
                totals[key] = before + 1

        await asyncio.gather(*(update(key) for key in work.updates))
        return totals

    return lambda work: asyncio.run(main(work))


SUITE = Suite(
    technique="concurrency.keyed_lock",
    variants=(
        Variant("threads, one lock", _threads(baseline.GlobalLock)),
        Variant("threads, keyed", _threads(optimized.KeyedLock)),
        Variant("tasks, one lock", _tasks(baseline.AsyncGlobalLock)),
        Variant("tasks, keyed", _tasks(optimized.AsyncKeyedLock)),
    ),
    datasets={
        "small": lambda: _work(30, 16, 0.001),
        "medium": lambda: _work(150, 50, 0.001),
        "large": lambda: _work(350, 150, 0.001),
    },
    notes="compare threads with threads and tasks with tasks; the wait stands for a slow write",
)
