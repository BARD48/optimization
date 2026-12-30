"""Hashing and pure Python counting: on the loop, all in threads, and each where it fits."""

from __future__ import annotations

import asyncio
import hashlib
import time
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.concurrency.off_loop import baseline, optimized
from velopt.concurrency.off_loop.optimized import HeavyPool

WORKERS = 2


@dataclass(frozen=True)
class Work:
    blocks: list[bytes]
    counts: list[int]


@dataclass(frozen=True)
class Outcome:
    results: list[str]
    longest_gap_s: float


@dataclass
class Ready:
    """What is made before the clock starts: a loop that lives on, and warm pools."""

    work: Work
    runner: asyncio.Runner
    threads: HeavyPool
    processes: HeavyPool | None


def digest(block: bytes) -> str:
    """Releases the interpreter lock while it works."""
    return hashlib.sha256(block).hexdigest()


def longest_chain(limit: int) -> str:
    """Pure Python: holds the interpreter lock all the time."""
    best = (0, 0)
    for start in range(1, limit):
        number, steps = start, 0
        while number != 1:
            number = number // 2 if number % 2 == 0 else 3 * number + 1
            steps += 1
        best = max(best, (steps, start))
    return f"{best[1]} takes {best[0]} steps"


def _prepare(with_processes: bool) -> Callable[[Work], Ready]:
    def setup(work: Work) -> Ready:
        runner = asyncio.Runner()

        async def pools() -> tuple[HeavyPool, HeavyPool | None]:
            threads = HeavyPool("thread", WORKERS)
            processes = HeavyPool("process", WORKERS) if with_processes else None
            if processes:
                warm = (optimized.run_heavy(longest_chain, 9, pool=processes) for _ in range(8))
                await asyncio.gather(*warm)
            return threads, processes

        return Ready(work, runner, *runner.run(pools()))

    return setup


def _finish(ready: Ready) -> None:
    ready.threads.close()
    if ready.processes:
        ready.processes.close()
    ready.runner.close()


async def _watched(jobs: list[Coroutine[Any, Any, str]]) -> Outcome:
    """Run the jobs next to a task that only wants to run often, and note its longest wait."""
    together = asyncio.gather(*jobs)
    worst, last = 0.0, time.perf_counter()
    while not together.done():
        await asyncio.sleep(0)
        now = time.perf_counter()
        worst, last = max(worst, now - last), now
    return Outcome(together.result(), worst)


def _on_the_loop(ready: Ready) -> Outcome:
    work = ready.work
    return ready.runner.run(
        _watched(
            [
                *(baseline.run_heavy(digest, block) for block in work.blocks),
                *(baseline.run_heavy(longest_chain, count) for count in work.counts),
            ]
        )
    )


def _in_pools(ready: Ready) -> Outcome:
    work, threads = ready.work, ready.threads
    for_python = ready.processes or threads
    return ready.runner.run(
        _watched(
            [
                *(optimized.run_heavy(digest, block, pool=threads) for block in work.blocks),
                *(optimized.run_heavy(longest_chain, n, pool=for_python) for n in work.counts),
            ]
        )
    )


def _work(count: int, size: int, chain: int) -> Work:
    return Work([bytes([number]) * size for number in range(count)], [chain + n for n in range(4)])


SUITE = Suite(
    technique="concurrency.off_loop",
    variants=(
        Variant("on the loop", _on_the_loop, _prepare(False), _finish),
        Variant("all in threads", _in_pools, _prepare(False), _finish),
        Variant("threads + processes", _in_pools, _prepare(True), _finish),
    ),
    datasets={
        "small": lambda: _work(4, 1_000_000, 200),
        "medium": lambda: _work(8, 4_000_000, 1_500),
        "large": lambda: _work(8, 10_000_000, 5_000),
    },
    equivalent=lambda expected, result: expected.results == result.results,
    observe=lambda outcome: {"longest_gap_ms": round(outcome.longest_gap_s * 1000, 3)},
    time_is_secondary=True,
    notes="longest_gap_ms is how long the event loop could run nothing else, in one run",
)
