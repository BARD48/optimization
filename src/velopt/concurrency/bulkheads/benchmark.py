"""Calls to three dependencies, one of which answers slowly and lets few calls in a second pass."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.bulkheads import baseline, optimized

TOTAL, SHARE = 20, 8
PATIENCE = 2.0
Limits = baseline.OnePool | optimized.Bulkheads


@dataclass(frozen=True)
class Call:
    at: float
    dependency: str
    seconds: float


@dataclass(frozen=True)
class Outcome:
    answers: list[int]
    healthy_waits: list[float]
    seconds: float


def _calls(count: int) -> list[Call]:
    pick, at, calls = random.Random(count), 0.0, []
    for _ in range(count):
        at += pick.expovariate(20)
        dependency = pick.choices(["prices", "stock", "reports"], [5, 4, 1])[0]
        seconds = pick.uniform(8, 12) if dependency == "reports" else pick.uniform(0.05, 0.2)
        calls.append(Call(at, dependency, seconds))
    return calls


def _client(make: Callable[[], Limits]) -> Callable[[list[Call]], Outcome]:
    async def work(calls: list[Call]) -> Outcome:
        loop, limits, waits = asyncio.get_running_loop(), make(), []
        began = next_report = loop.time()

        async def report_quota() -> None:
            nonlocal next_report
            next_report = max(loop.time(), next_report + 0.5)
            await asyncio.sleep(next_report - loop.time())

        async def one(number: int, call: Call) -> int:
            await asyncio.sleep(call.at)
            asked, slow = loop.time(), call.dependency == "reports"
            async with limits.slot(call.dependency, ready=report_quota if slow else None):
                if not slow:
                    waits.append(loop.time() - asked)
                await asyncio.sleep(call.seconds)
            return number * number

        answers = await asyncio.gather(*(one(n, call) for n, call in enumerate(calls)))
        return Outcome(answers, waits, loop.time() - began)

    return lambda calls: run_virtual(work(calls))


SUITE = Suite(
    technique="concurrency.bulkheads",
    variants=(
        Variant("one pool of 20 slots", _client(lambda: baseline.OnePool(TOTAL))),
        Variant(
            "20 slots, 8 for each dependency",
            _client(lambda: optimized.Bulkheads(TOTAL, share=SHARE)),
        ),
    ),
    datasets={
        "small": lambda: _calls(400),
        "medium": lambda: _calls(2000),
        "large": lambda: _calls(8000),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {
        "healthy_wait_ms": round(1000 * sum(outcome.healthy_waits) / len(outcome.healthy_waits)),
        "healthy_waits_over_2_s": sum(wait > PATIENCE for wait in outcome.healthy_waits),
        "all_done_after_s": round(outcome.seconds),
    },
    time_is_secondary=True,
    notes="all seconds are simulated; one call in ten goes to a dependency that takes ten seconds",
)
