"""Files of very different size on their way from a fast reader to a slow writer."""

from __future__ import annotations

import asyncio
import random
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.byte_bounded_queue import baseline, optimized

LIMIT = 2**20


@dataclass(frozen=True)
class Outcome:
    checksums: list[int]
    most_bytes: int


def _sizes(count: int) -> list[int]:
    """Mostly some kilobytes, and one in twenty around a megabyte."""
    pick = random.Random(count)
    return [
        pick.randrange(200_000, 1_300_000) if pick.random() < 0.05 else pick.randrange(1, 20_000)
        for _ in range(count)
    ]


def _transfer(make: Callable[[], Any]) -> Callable[[list[int]], Outcome]:
    async def work(sizes: list[int]) -> Outcome:
        queue, most_bytes = make(), 0

        async def read() -> None:
            nonlocal most_bytes
            for number, size in enumerate(sizes):
                await queue.put((b"%08d" % number) * (size // 8 + 1))
                most_bytes = max(most_bytes, queue.held_bytes)
            await queue.put(b"")

        async def write() -> list[int]:
            checksums = []
            while data := await queue.get():
                await asyncio.sleep(1)
                checksums.append(zlib.crc32(data))
            return checksums

        reader = asyncio.create_task(read())
        checksums = await write()
        await reader
        return Outcome(checksums, most_bytes)

    return lambda sizes: run_virtual(work(sizes))


SUITE = Suite(
    technique="concurrency.byte_bounded_queue",
    variants=(
        Variant("64 items", _transfer(lambda: baseline.CountQueue(max_items=64))),
        Variant(
            "64 items and 1 MiB",
            _transfer(lambda: optimized.ByteQueue(max_items=64, max_bytes=LIMIT)),
        ),
    ),
    datasets={
        "small": lambda: _sizes(80),
        "medium": lambda: _sizes(400),
        "large": lambda: _sizes(1500),
    },
    equivalent=lambda expected, result: expected.checksums == result.checksums,
    observe=lambda outcome: {"most_bytes": outcome.most_bytes},
    time_is_secondary=True,
    notes="most_bytes is the most that was in the queue; compare the python peak as well",
)
