"""Many streams of which only the first items are read.

Each open stream holds something, here only a number that is counted. The reader works on what it
got before it gives the event loop a turn, as real code does.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.io.close_cut_stream.baseline import take
from velopt.io.close_cut_stream.optimized import closing_stream

Take = Callable[[AsyncGenerator[int, None], int], Awaitable[list[int]]]


@dataclass(frozen=True)
class Outcome:
    taken: list[list[int]]
    most_open: int


async def _take_and_close(stream: AsyncGenerator[int, None], count: int) -> list[int]:
    async with closing_stream(stream):
        return await take(stream, count)


async def _read_many(streams: int, take_some: Take) -> Outcome:
    is_open = most = 0

    async def produce(start: int) -> AsyncGenerator[int, None]:
        nonlocal is_open, most
        is_open += 1
        most = max(most, is_open)
        try:
            for number in range(start, start + 1000):
                yield number
        finally:
            is_open -= 1

    taken = []
    for start in range(streams):
        taken.append(await take_some(produce(start), 3))
    return Outcome(taken, most)


def _with(take_some: Take) -> Callable[[int], Outcome]:
    return lambda streams: asyncio.run(_read_many(streams, take_some))


SUITE = Suite(
    technique="io.close_cut_stream",
    variants=(
        Variant("bare loop", _with(take)),
        Variant("closed at once", _with(_take_and_close)),
    ),
    datasets={"small": lambda: 200, "medium": lambda: 2_000, "large": lambda: 10_000},
    equivalent=lambda expected, result: expected.taken == result.taken,
    observe=lambda result: {"most_streams_open": result.most_open},
    time_is_secondary=True,
    notes="most_streams_open: how many producers were alive at the same time",
)
