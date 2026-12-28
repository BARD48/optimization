"""Jobs that finish, fail, take too long, are given up or are stopped. Time is simulated."""

from __future__ import annotations

import asyncio
import random
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.effect_reason.baseline import ScatteredCounts
from velopt.concurrency.effect_reason.optimized import CancelReason, JobEnds

DEADLINE, SHUTDOWN_AT = 5.0, 50.0


@dataclass(frozen=True)
class Job:
    begins: float
    seconds: float
    #: What happens at its end: nothing, an error, or a time limit of something it calls.
    fault: str | None
    #: The caller gives up after so many seconds.
    patience: float | None

    @property
    def limits(self) -> list[tuple[float, str]]:
        """After how many seconds the job would end in which way, the first one first."""
        ways = [
            (DEADLINE, CancelReason.DEADLINE.value),
            (SHUTDOWN_AT - self.begins, CancelReason.SHUTDOWN.value),
            (self.seconds, "failed" if self.fault else "done"),
        ]
        if self.patience is not None:
            ways.append((self.patience, CancelReason.CALLER.value))
        return sorted(ways)


@dataclass(frozen=True)
class Outcome:
    #: Which jobs were done.
    results: list[bool]
    counted: dict[str, int]
    truth: dict[str, int]

    @property
    def wrong(self) -> int:
        """By how much the figures are off, added up over all kinds of ends."""
        return sum(abs(self.counted[end] - self.truth.get(end, 0)) for end in self.counted)


def make_jobs(count: int, seed: int = 1) -> list[Job]:
    """Jobs whose first end is clearly the first one.

    An event loop treats timers that lie within one step of its clock as one moment, so of two ends
    that close together either may win.
    """
    pick = random.Random(seed)
    jobs: list[Job] = []
    while len(jobs) < count:
        job = Job(
            begins=pick.uniform(0, SHUTDOWN_AT - 0.1),
            seconds=pick.uniform(0.1, 7),
            fault=pick.choice((None, None, None, "error", "timeout")),
            patience=pick.uniform(0.1, 9) if pick.random() < 0.3 else None,
        )
        first, second = job.limits[:2]
        if second[0] - first[0] > 0.05:
            jobs.append(job)
    return jobs


def _through(make: Callable[[], Any]) -> Callable[[list[Job]], Outcome]:
    async def work(jobs: list[Job]) -> Outcome:
        ends = make()

        async def body(job: Job) -> bool:
            await asyncio.sleep(job.begins)
            async with ends.job(timeout=DEADLINE):
                await asyncio.sleep(job.seconds)
                if job.fault:
                    raise TimeoutError("inner") if job.fault == "timeout" else OSError("away")
            return True

        async def call(job: Job) -> bool:
            task = asyncio.create_task(body(job))
            if job.patience is not None:
                asyncio.get_running_loop().call_later(job.begins + job.patience, task.cancel)
            await asyncio.wait({task})
            return not task.cancelled() and task.exception() is None

        async def stop() -> None:
            await asyncio.sleep(SHUTDOWN_AT)
            ends.shutdown()

        results = await asyncio.gather(*(call(job) for job in jobs), stop())
        truth = Counter(job.limits[0][1] for job in jobs)
        return Outcome([bool(result) for result in results[:-1]], dict(ends.counts), dict(truth))

    return lambda jobs: run_virtual(work(jobs))


SUITE = Suite(
    technique="concurrency.effect_reason",
    variants=(
        Variant("a counter here and there", _through(ScatteredCounts)),
        Variant("one count at the exit", _through(JobEnds)),
    ),
    datasets={
        "small": lambda: make_jobs(150),
        "medium": lambda: make_jobs(1_500),
        "large": lambda: make_jobs(6_000),
    },
    equivalent=lambda expected, result: expected.results == result.results,
    observe=lambda outcome: {
        "jobs": len(outcome.results),
        "ends_counted": sum(outcome.counted.values()),
        "off_by": outcome.wrong,
    },
    time_is_secondary=True,
    notes="off_by compares the counts with how the jobs really ended, added up over all reasons",
)
