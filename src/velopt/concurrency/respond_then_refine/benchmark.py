"""Answers with three extras, one of which is slow now and then."""

from __future__ import annotations

import asyncio
import random
from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping
from contextlib import aclosing
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.respond_then_refine import baseline, optimized

Extras = Mapping[str, Callable[[], Awaitable[Any]]]
Answers = Callable[
    [Callable[[Mapping[str, Any]], Any], Extras], AsyncGenerator[optimized.Refined[Any], None]
]


@dataclass(frozen=True)
class Outcome:
    last: list[tuple[str, ...]]
    first_ms: float
    slowest_first_ms: float
    last_ms: float
    offered: int


def _requests(count: int) -> list[dict[str, float]]:
    """The seconds each extra takes: mostly quick, sometimes seconds."""
    pick = random.Random(count)
    return [
        {
            "spelling": pick.uniform(0.01, 0.05),
            "order": pick.uniform(0.05, 0.4),
            "related": pick.choice([0.1, 0.2, 0.3, 4.0]) * pick.uniform(0.8, 1.2),
        }
        for _ in range(count)
    ]


def _serve(answers: Answers) -> Callable[[list[dict[str, float]]], Outcome]:
    async def one(seconds: dict[str, float]) -> tuple[tuple[str, ...], float, float, int]:
        loop = asyncio.get_running_loop()
        began, times, value = loop.time(), [], ()

        def extra(name: str) -> Callable[[], Awaitable[str]]:
            return lambda: asyncio.sleep(seconds[name], f"{name} {seconds[name]:.3f}")

        results = answers(
            lambda found: tuple(sorted(found.values())), {name: extra(name) for name in seconds}
        )
        async with aclosing(results):
            async for result in results:
                times.append(1000 * (loop.time() - began))
                value = result.value
        return value, times[0], times[-1], len(times)

    async def serve(requests: list[dict[str, float]]) -> Outcome:
        values, first, last, offered = zip(
            *await asyncio.gather(*(one(seconds) for seconds in requests)), strict=True
        )
        count = len(requests)
        return Outcome(
            list(values), sum(first) / count, max(first), sum(last) / count, sum(offered)
        )

    return lambda requests: run_virtual(serve(requests))


SUITE = Suite(
    technique="concurrency.respond_then_refine",
    variants=(
        Variant("wait for all extras", _serve(baseline.complete)),
        Variant(
            "answer after 150 ms, refine once",
            _serve(lambda build, extras: optimized.refining(build, extras, patience=0.15)),
        ),
    ),
    datasets={
        "small": lambda: _requests(40),
        "medium": lambda: _requests(400),
        "large": lambda: _requests(3000),
    },
    equivalent=lambda expected, result: expected.last == result.last,
    observe=lambda outcome: {
        "first_answer_ms": round(outcome.first_ms),
        "slowest_first_answer_ms": round(outcome.slowest_first_ms),
        "last_answer_ms": round(outcome.last_ms),
        "results_offered": outcome.offered,
    },
    time_is_secondary=True,
    notes="all milliseconds are simulated; the last answers of both variants are compared",
)
