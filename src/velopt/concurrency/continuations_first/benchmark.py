"""Jobs of four steps arrive faster than they can be done. Time is simulated."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.continuations_first.baseline import OneQueueGate
from velopt.concurrency.continuations_first.optimized import AdmissionGate, GateFull

STEPS = 4
SLOTS = 4
WAITING = 12


@dataclass(frozen=True)
class Job:
    number: int
    arrives: float
    seconds: tuple[float, ...]


@dataclass(frozen=True)
class Outcome:
    #: Number of the job -> its answer, for the jobs that were finished.
    finished: dict[int, str]
    #: Number of the job -> steps that were done before it was refused.
    refused: dict[int, int]


def make_jobs(count: int, seed: int = 1) -> list[Job]:
    """About a third more work than the slots can do."""
    pick, now, jobs = random.Random(seed), 0.0, []
    for number in range(count):
        now += pick.expovariate(1.33)
        jobs.append(Job(number, now, tuple(pick.uniform(0.5, 1.5) for _ in range(STEPS))))
    return jobs


def _through(make: Callable[[], Any]) -> Callable[[list[Job]], Outcome]:
    async def work(jobs: list[Job]) -> Outcome:
        gate, loop = make(), asyncio.get_running_loop()
        start, finished, refused = loop.time(), {}, {}

        async def run(job: Job) -> None:
            await asyncio.sleep(start + job.arrives - loop.time())
            done: list[str] = []
            try:
                with gate.admit() as admission:
                    for seconds in job.seconds:
                        async with admission.step():
                            await asyncio.sleep(seconds)
                            done.append(f"{seconds:.3f}")
                        await asyncio.sleep(0.2)  # something that needs no slot
                finished[job.number] = " ".join(done)
            except GateFull:
                refused[job.number] = len(done)

        async with asyncio.TaskGroup() as group:
            for job in jobs:
                group.create_task(run(job))
        return Outcome(finished, refused)

    return lambda jobs: run_virtual(work(jobs))


def agree(expected: Outcome, result: Outcome) -> bool:
    """Every job has one end, and a job that both have finished has the same answer."""
    both = expected.finished.keys() & result.finished.keys()
    return (
        all(expected.finished[number] == result.finished[number] for number in both)
        and expected.finished.keys() | expected.refused.keys()
        == result.finished.keys() | result.refused.keys()
        and not result.finished.keys() & result.refused.keys()
    )


SUITE = Suite(
    technique="concurrency.continuations_first",
    variants=(
        Variant("one bounded queue", _through(lambda: OneQueueGate(SLOTS, WAITING))),
        Variant("bound on new jobs", _through(lambda: AdmissionGate(SLOTS, SLOTS + WAITING))),
    ),
    datasets={
        "small": lambda: make_jobs(60),
        "medium": lambda: make_jobs(300),
        "large": lambda: make_jobs(1_200),
    },
    equivalent=agree,
    observe=lambda outcome: {
        "finished": len(outcome.finished),
        "refused_at_the_door": sum(steps == 0 for steps in outcome.refused.values()),
        "steps_thrown_away": sum(outcome.refused.values()),
    },
    time_is_secondary=True,
    notes="both keep at most 16 jobs' steps running or waiting; the same jobs arrive",
)
