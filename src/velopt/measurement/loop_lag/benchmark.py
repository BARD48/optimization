"""The mean of request times against the probe, with one blocking handler of known length."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Mapping
from dataclasses import dataclass
from functools import partial

from velopt.bench import Suite, Variant
from velopt.measurement.loop_lag import baseline, optimized


@dataclass(frozen=True)
class Load:
    requests: int
    stall: float


@dataclass(frozen=True)
class Watched:
    answers: tuple[int, ...]
    shown: float
    stall: float


async def _handle(load: Load, number: int) -> int:
    if number == load.requests // 2:
        end = time.perf_counter() + load.stall
        while time.perf_counter() < end:
            sum(range(100))
    await asyncio.sleep(0)
    return number * number


async def _request_times(load: Load) -> Watched:
    times = baseline.RequestTimes()
    answers = [await times.timed(partial(_handle, load, number)) for number in range(load.requests)]
    return Watched(tuple(answers), times.mean, load.stall)


async def _probe(load: Load) -> Watched:
    async with optimized.LoopLagProbe(interval=0.002) as probe:
        answers = [await _handle(load, number) for number in range(load.requests)]
    return Watched(tuple(answers), probe.summary().worst, load.stall)


def _facts(watched: Watched) -> Mapping[str, float]:
    return {
        "shown_ms": round(1000 * watched.shown, 3),
        "stall_ms": round(1000 * watched.stall, 3),
    }


SUITE = Suite(
    technique="measurement.loop_lag",
    variants=(
        Variant("mean of request times", lambda load: asyncio.run(_request_times(load))),
        Variant("lag probe", lambda load: asyncio.run(_probe(load))),
    ),
    datasets={
        "small": lambda: Load(500, 0.02),
        "medium": lambda: Load(5_000, 0.04),
        "large": lambda: Load(50_000, 0.08),
    },
    equivalent=lambda a, b: a.answers == b.answers,
    observe=_facts,
    time_is_secondary=True,
    notes="shown_ms: the figure each way reports for a loop that stood still for stall_ms",
)
