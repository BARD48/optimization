"""Blocks from a fast source, hashed by a few tasks: an endless queue against a limited one."""

from __future__ import annotations

import asyncio
import hashlib
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.concurrency.bounded_pipeline import baseline, optimized
from velopt.concurrency.bounded_pipeline.optimized import PipelineStats


@dataclass(frozen=True)
class Work:
    blocks: int
    size: int

    async def produce(self) -> AsyncIterator[bytes]:
        for number in range(self.blocks):
            yield number.to_bytes(4, "big") * (self.size // 4)
            await asyncio.sleep(0)


@dataclass(frozen=True)
class Outcome:
    digests: list[str]
    stats: PipelineStats


async def _digest(block: bytes) -> str:
    for _ in range(8):  # stands for the waits of a real step: a disk, a service
        await asyncio.sleep(0)
    return hashlib.sha256(block).hexdigest()


def _endless(work: Work) -> Outcome:
    digests: list[str] = []
    stats = asyncio.run(baseline.run_pipeline(work.produce(), _digest, digests.append))
    return Outcome(digests, stats)


def _limited(ordered: bool) -> Callable[[Work], Outcome]:
    def run(work: Work) -> Outcome:
        digests: list[str] = []
        stats = asyncio.run(
            optimized.run_pipeline(work.produce(), _digest, digests.append, ordered=ordered)
        )
        return Outcome(digests if ordered else sorted(digests), stats)

    return run


def _same(expected: Outcome, result: Outcome) -> bool:
    return expected.digests == result.digests or sorted(expected.digests) == result.digests


SUITE = Suite(
    technique="concurrency.bounded_pipeline",
    variants=(
        Variant("endless queue", _endless),
        Variant("limited, ordered", _limited(True)),
        Variant("limited, any order", _limited(False)),
    ),
    datasets={
        "small": lambda: Work(100, 16_000),
        "medium": lambda: Work(500, 64_000),
        "large": lambda: Work(3000, 64_000),
    },
    equivalent=_same,
    observe=lambda outcome: {
        "peak_queued": outcome.stats.peak_queued,
        "peak_open": outcome.stats.peak_open,
    },
    time_is_secondary=True,
    notes="the point is the queue's length and Python's peak memory, not the time",
)
