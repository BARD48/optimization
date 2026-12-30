"""Many short calls: all at once, behind a semaphore, and through a few tasks."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Iterator
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.concurrency.fan_out_limit import baseline, optimized

LIMIT = 20

Work = Callable[[bytes], Awaitable[int]]


@dataclass(frozen=True)
class Outcome:
    results: list[int]
    most_open: int


def _requests(count: int) -> Iterator[bytes]:
    for number in range(count):
        yield number.to_bytes(4, "big") * 250


def _variant(name: str, gather: Callable[[Work, Iterator[bytes]], Awaitable[list[int]]]) -> Variant:
    async def main(count: int) -> Outcome:
        now_open = most = 0

        async def call(request: bytes) -> int:
            nonlocal now_open, most
            now_open += 1
            most = max(most, now_open)
            for _ in range(3):  # stands for the wait for a service
                await asyncio.sleep(0)
            now_open -= 1
            return int.from_bytes(request[:4], "big") * 3

        return Outcome(await gather(call, _requests(count)), most)

    return Variant(name, lambda count: asyncio.run(main(count)))


SUITE = Suite(
    technique="concurrency.fan_out_limit",
    variants=(
        _variant("gather", baseline.gather_all),
        _variant(
            "gather + semaphore",
            lambda work, items: baseline.gather_with_semaphore(work, items, limit=LIMIT),
        ),
        _variant(
            "gather_limited",
            lambda work, items: optimized.gather_limited(work, items, limit=LIMIT),
        ),
    ),
    datasets={
        "small": lambda: 500,
        "medium": lambda: 5_000,
        "large": lambda: 12_000,
    },
    equivalent=lambda expected, result: expected.results == result.results,
    observe=lambda outcome: {"most_open": outcome.most_open},
    notes="most_open is how many calls the service saw at once; compare Python's peak memory too",
)
