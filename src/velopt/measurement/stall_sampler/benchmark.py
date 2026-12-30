"""A late callback against the sampler, with one known function that blocks the loop."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.stall_sampler import baseline, optimized


@dataclass(frozen=True)
class Load:
    requests: int
    stall: float


@dataclass(frozen=True)
class Watched:
    answers: tuple[int, ...]
    seconds: float
    named: bool
    stall: float


def blocking_function(seconds: float) -> None:
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        sum(range(100))


async def _serve(load: Load) -> tuple[int, ...]:
    answers = []
    for number in range(load.requests):
        if number == load.requests // 2:
            blocking_function(load.stall)
        answers.append(number * number)
        await asyncio.sleep(0)
    return tuple(answers)


async def _late_callback(load: Load) -> Watched:
    async with baseline.LateCallback(interval=0.005) as late:
        answers = await _serve(load)
    return Watched(answers, late.stalled, False, load.stall)


async def _sampled(load: Load) -> Watched:
    async with optimized.StallSampler(threshold=0.005, interval=0.005) as sampler:
        answers = await _serve(load)
    guilty = [
        site
        for site in sampler.report()
        if any(name.startswith("blocking_function ") for name in site.stack)
    ]
    return Watched(answers, sum(s.seconds for s in guilty), bool(guilty), load.stall)


def _facts(watched: Watched) -> Mapping[str, float]:
    return {
        "function_named": float(watched.named),
        "found_ms": round(1000 * watched.seconds, 1),
        "stall_ms": round(1000 * watched.stall, 1),
    }


SUITE = Suite(
    technique="measurement.stall_sampler",
    variants=(
        Variant("late callback", lambda load: asyncio.run(_late_callback(load))),
        Variant("stall sampler", lambda load: asyncio.run(_sampled(load))),
    ),
    datasets={
        "small": lambda: Load(200, 0.045),
        "medium": lambda: Load(5_000, 0.15),
        "large": lambda: Load(20_000, 0.3),
    },
    equivalent=lambda a, b: a.answers == b.answers,
    observe=_facts,
    time_is_secondary=True,
    notes="function_named: 1 when the report names the function that blocked for stall_ms",
)
