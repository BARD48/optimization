"""A limit on jobs against a budget in bytes, for jobs of very different sizes."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.reliability.memory_admission import MemoryBudget
from velopt.reliability.memory_admission.baseline import JobLimit

KIB = 1024


@dataclass(frozen=True)
class Load:
    """Sizes of the jobs in bytes, and the memory all of them together may take."""

    sizes: list[int]
    limit: int


@dataclass(frozen=True)
class Outcome:
    results: list[int]
    peak: int
    limit: int


def _load(jobs: int, limit: int) -> Load:
    """Many small jobs and a few large ones that arrive close together."""
    pick = random.Random(jobs)
    sizes = [pick.randrange(limit // 64, limit // 16) for _ in range(jobs)]
    for start in range(4, jobs, 20):
        for large in range(start, min(jobs, start + 5)):
            sizes[large] = pick.randrange(limit // 3, limit // 2)
    return Load(sizes, limit)


async def _job(gate: Any, size: int) -> int:
    async with gate.reserve(size):
        buffer = bytearray(size)
        for turn in range(4):
            buffer[turn] = turn + 1
            await asyncio.sleep(0)
        return sum(buffer[:8]) + len(buffer)


def _run(gate_for: Callable[[Load], Any]) -> Callable[[Load], Outcome]:
    async def all_jobs(load: Load) -> Outcome:
        gate = gate_for(load)
        results = await asyncio.gather(*(_job(gate, size) for size in load.sizes))
        return Outcome(list(results), gate.peak, load.limit)

    return lambda load: asyncio.run(all_jobs(load))


def _count(load: Load) -> JobLimit:
    """The number of jobs that would fit if every job were of average size."""
    return JobLimit(max(1, load.limit * len(load.sizes) // sum(load.sizes)))


SUITE = Suite(
    technique="reliability.memory_admission",
    variants=(
        Variant("limit on jobs", _run(_count)),
        Variant("budget in bytes", _run(lambda load: MemoryBudget(load.limit))),
    ),
    datasets={
        "small": lambda: _load(40, 512 * KIB),
        "medium": lambda: _load(120, 2048 * KIB),
        "large": lambda: _load(400, 4096 * KIB),
    },
    equivalent=lambda expected, result: expected.results == result.results,
    observe=lambda outcome: {"peak_share_of_limit": outcome.peak / outcome.limit},
    time_is_secondary=True,
    notes="a peak_share_of_limit above 1 means more memory was in use than allowed",
)
