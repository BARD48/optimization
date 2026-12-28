"""A producer of blocks and a pool that hashes them: the plain pool against the bounded one."""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.concurrency.bounded_executor.baseline import PlainExecutor
from velopt.concurrency.bounded_executor.optimized import BoundedExecutor

WORKERS = 4


@dataclass(frozen=True)
class Work:
    blocks: int
    size: int

    def produce(self) -> Iterator[bytes]:
        """Made one at a time, as by a reader; a queue decides how many exist together."""
        for number in range(self.blocks):
            yield number.to_bytes(4, "big") * (self.size // 4)


@dataclass(frozen=True)
class Outcome:
    digests: list[str]
    peak_waiting: int


def _digest(block: bytes) -> str:
    return hashlib.sha256(block).hexdigest()


def _plain(work: Work) -> Outcome:
    with PlainExecutor(WORKERS) as pool:
        digests = list(pool.map(_digest, work.produce()))
    return Outcome(digests, pool.peak_waiting)


def _bounded(max_waiting: int) -> Callable[[Work], Outcome]:
    def run(work: Work) -> Outcome:
        with BoundedExecutor(WORKERS, max_waiting) as pool:
            digests = list(pool.map(_digest, work.produce()))
        return Outcome(digests, pool.peak_waiting)

    return run


SUITE = Suite(
    technique="concurrency.bounded_executor",
    variants=(
        Variant("plain pool", _plain),
        Variant("bounded, 4 waiting", _bounded(4)),
        Variant("bounded, 32 waiting", _bounded(32)),
    ),
    datasets={
        "small": lambda: Work(100, 64_000),
        "medium": lambda: Work(500, 128_000),
        "large": lambda: Work(1500, 256_000),
    },
    equivalent=lambda expected, result: expected.digests == result.digests,
    observe=lambda outcome: {"peak_waiting": outcome.peak_waiting},
    time_is_secondary=True,
    notes="the point is the queue's length and Python's peak memory, not the time",
)
