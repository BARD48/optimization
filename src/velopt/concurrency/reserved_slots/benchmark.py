"""Long background jobs are waiting, and for a while urgent requests come as fast as they can go.

A job's length is a number of turns of the event loop, so the waits are the same on every machine.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.concurrency.reserved_slots.baseline import OneLimit
from velopt.concurrency.reserved_slots.optimized import PriorityLimiter

SLOTS = 4
BACKGROUND_TURNS = 40
URGENT_TURNS = 4


@dataclass(frozen=True)
class Work:
    background: int
    urgent: int


@dataclass(frozen=True)
class Outcome:
    done: list[str]
    urgent_waits: list[int]
    background_in_rush: int


async def _main(limit: Any, work: Work) -> Outcome:
    now, done, waits, urgent_left, in_rush = 0, [], [], work.urgent, 0

    async def background(number: int) -> None:
        nonlocal in_rush
        async with limit.slot(urgent=False):
            for _ in range(BACKGROUND_TURNS):
                await asyncio.sleep(0)
        done.append(f"background {number}")
        in_rush += urgent_left > 0

    async def urgent(number: int) -> None:
        nonlocal urgent_left
        asked = now
        async with limit.slot(urgent=True):
            waits.append(now - asked)
            for _ in range(URGENT_TURNS):
                await asyncio.sleep(0)
        done.append(f"urgent {number}")
        urgent_left -= 1

    async with asyncio.TaskGroup() as group:
        for number in range(work.background):
            group.create_task(background(number))
        for number in range(work.urgent):  # one for each turn of the loop
            group.create_task(urgent(number))
            now += 1
            await asyncio.sleep(0)
        while len(done) < work.background + work.urgent:
            now += 1
            await asyncio.sleep(0)
    return Outcome(sorted(done), sorted(waits), in_rush)


def _variant(make: Callable[[], Any]) -> Callable[[Work], Outcome]:
    return lambda work: asyncio.run(_main(make(), work))


SUITE = Suite(
    technique="concurrency.reserved_slots",
    variants=(
        Variant("one semaphore", _variant(lambda: OneLimit(SLOTS))),
        Variant(
            "strict priority",
            _variant(lambda: PriorityLimiter(SLOTS, urgent_reserved=0, background_reserved=0)),
        ),
        Variant("a reserve for each", _variant(lambda: PriorityLimiter(SLOTS))),
    ),
    datasets={
        "small": lambda: Work(20, 200),
        "medium": lambda: Work(100, 1_000),
        "large": lambda: Work(300, 3_000),
    },
    equivalent=lambda expected, result: expected.done == result.done,
    observe=lambda outcome: {
        "urgent_median": outcome.urgent_waits[len(outcome.urgent_waits) // 2],
        "urgent_worst": outcome.urgent_waits[-1],
        "background_in_rush": outcome.background_in_rush,
    },
    time_is_secondary=True,
    notes="waits in turns of the event loop; background jobs done before the last urgent one",
)
