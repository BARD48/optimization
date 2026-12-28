"""Bulk jobs beside live calls that come in waves, on a machine that all of them share."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.yield_to_foreground import baseline, optimized

MOST = 8
#: In each minute the live calls come during the first 15 seconds, about ten a second.
WAVE, QUIET = 15.0, 45.0

Limits = baseline.FixedBackground | optimized.ForegroundAware


@dataclass(frozen=True)
class Outcome:
    answers: list[int]
    seconds: float
    live_calls: int
    live_milliseconds: float


def _bulk(make: Callable[[], Limits]) -> Callable[[int], Outcome]:
    async def work(jobs: int) -> Outcome:
        loop, limits, pick = asyncio.get_running_loop(), make(), random.Random(jobs)
        started, running, live = loop.time(), 0, []

        async def job(number: int) -> int:
            nonlocal running
            async with limits.background():
                running += 1
                await asyncio.sleep(1)
                running -= 1
            return number * number

        async def live_call() -> None:
            with limits.foreground():
                began = loop.time()
                for _ in range(5):  # each background job makes every step slower
                    await asyncio.sleep(0.02 * (1 + running))
                live.append(loop.time() - began)

        async def traffic(calls: asyncio.TaskGroup) -> None:
            while True:
                until = loop.time() + WAVE
                while loop.time() < until:
                    calls.create_task(live_call())
                    await asyncio.sleep(pick.uniform(0.05, 0.15))
                await asyncio.sleep(QUIET)

        async with asyncio.TaskGroup() as calls:
            stream = calls.create_task(traffic(calls))
            answers = await asyncio.gather(*(job(number) for number in range(jobs)))
            seconds = loop.time() - started
            stream.cancel()
        return Outcome(answers, seconds, len(live), 1000 * sum(live) / len(live))

    return lambda jobs: run_virtual(work(jobs))


def _aware() -> Limits:
    clock = asyncio.get_running_loop().time
    return optimized.ForegroundAware(MOST, busy=5, window=3, settle=2, clock=clock)


SUITE = Suite(
    technique="concurrency.yield_to_foreground",
    variants=(
        Variant("always 1", _bulk(lambda: baseline.FixedBackground(1))),
        Variant(f"always {MOST}", _bulk(lambda: baseline.FixedBackground(MOST))),
        Variant("follows the live calls", _bulk(_aware)),
    ),
    datasets={"small": lambda: 30, "medium": lambda: 150, "large": lambda: 600},
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {
        "bulk_done_after_s": outcome.seconds,
        "live_call_ms": outcome.live_milliseconds,
    },
    time_is_secondary=True,
    notes="all seconds are simulated; live calls take 100 ms without and 200 ms with one bulk job",
)
