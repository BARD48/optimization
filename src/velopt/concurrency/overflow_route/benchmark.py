"""Bursts of calls for a path with four places that also breaks down for a while."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.overflow_route import baseline, optimized
from velopt.concurrency.overflow_route.optimized import RouteCounts


@dataclass(frozen=True)
class Outcome:
    answers: list[int]
    counts: RouteCounts
    longest: float
    seconds: float


async def _preferred(number: int) -> int:
    """Half a second; down for 10 seconds out of 30, and then a call hangs until its timeout."""
    if 10 <= asyncio.get_running_loop().time() % 30 < 20:
        await asyncio.sleep(2)
        raise TimeoutError
    await asyncio.sleep(0.5)
    return number * 3


async def _alternative(number: int) -> int:
    await asyncio.sleep(1.2)
    return number * 3


def _calls(make: Callable[[], Any]) -> Callable[[int], Outcome]:
    async def work(count: int) -> Outcome:
        route, now = make(), asyncio.get_running_loop().time
        started = now()
        times = []

        async def one(number: int) -> int:
            await asyncio.sleep(number // 20)  # 20 calls arrive every second
            arrived = now()
            answer: int = await route(number)
            times.append(now() - arrived)
            return answer

        answers = await asyncio.gather(*(one(number) for number in range(count)))
        return Outcome(answers, route.counts, max(times), now() - started)

    return lambda count: run_virtual(work(count))


def _overflow() -> Any:
    clock = asyncio.get_running_loop().time
    return optimized.OverflowRoute(
        _preferred, _alternative, running=4, waiting=4, rest=5, clock=clock
    )


SUITE = Suite(
    technique="concurrency.overflow_route",
    variants=(
        Variant(
            "wait for the preferred",
            _calls(lambda: baseline.QueueForPreferred(_preferred, _alternative, running=4)),
        ),
        Variant("overflow", _calls(_overflow)),
    ),
    datasets={"small": lambda: 300, "medium": lambda: 2000, "large": lambda: 5000},
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {
        "longest_call_s": outcome.longest,
        "simulated_s": outcome.seconds,
        "failed": outcome.counts.failed,
        "by_preferred": outcome.counts.preferred,
    },
    time_is_secondary=True,
    notes="20 calls arrive each simulated second; the preferred path can do 8 of them",
)
