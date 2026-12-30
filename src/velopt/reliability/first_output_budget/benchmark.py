"""Streams with an optional phase that is mostly short and sometimes does not end."""

from __future__ import annotations

import asyncio
import random
from collections.abc import AsyncGenerator, AsyncIterator, Callable
from contextlib import aclosing
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.reliability.first_output_budget import baseline, optimized

TOTAL, FIRST = 60.0, 5.0
Reader = Callable[
    [Callable[[bool], AsyncIterator[int]], Callable[[int], bool]], AsyncGenerator[int]
]


@dataclass(frozen=True)
class Outcome:
    outputs: list[list[int]]
    first_after: list[float]
    produced: int


def _phases(count: int) -> list[int]:
    """Items of the optional phase, ten in a second. One stream in ten never comes to an end."""
    pick = random.Random(count)
    return [pick.randint(5, 30) if pick.random() < 0.9 else 10**6 for _ in range(count)]


def _read(reader: Reader) -> Callable[[list[int]], Outcome]:
    async def one(preparations: int) -> tuple[list[int], float, int]:
        loop = asyncio.get_running_loop()
        began, first, output, produced = loop.time(), None, [], 0

        async def stream(optional_phase: bool) -> AsyncIterator[int]:
            nonlocal produced
            for number in range(-preparations if optional_phase else 0, 20):
                await asyncio.sleep(0.1)
                produced += 1
                yield number

        items = reader(stream, lambda number: number >= 0)
        async with aclosing(items):
            async for item in items:
                first = first or loop.time() - began
                output.append(item)
        return output, first or 0.0, produced

    async def work(phases: list[int]) -> Outcome:
        outputs, first, produced = zip(*await asyncio.gather(*map(one, phases)), strict=True)
        return Outcome(list(outputs), list(first), sum(produced))

    return lambda phases: run_virtual(work(phases))


SUITE = Suite(
    technique="reliability.first_output_budget",
    variants=(
        Variant(
            "one cap of 60 s",
            _read(lambda stream, useful: baseline.one_cap(stream, useful, total_seconds=TOTAL)),
        ),
        Variant(
            "5 s until the first output",
            _read(
                lambda stream, useful: optimized.first_within(
                    stream,
                    useful,
                    first_seconds=FIRST,
                    total_seconds=TOTAL,
                    clock=asyncio.get_running_loop().time,
                )
            ),
        ),
    ),
    datasets={
        "small": lambda: _phases(10),
        "medium": lambda: _phases(60),
        "large": lambda: _phases(250),
    },
    equivalent=lambda expected, result: expected.outputs == result.outputs,
    observe=lambda outcome: {
        "first_output_s": round(sum(outcome.first_after) / len(outcome.first_after), 1),
        "slowest_first_output_s": round(max(outcome.first_after), 1),
        "items_produced": outcome.produced,
    },
    time_is_secondary=True,
    notes="all seconds are simulated; items produced include those nobody could use",
)
