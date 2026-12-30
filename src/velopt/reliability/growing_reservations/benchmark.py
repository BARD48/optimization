"""Jobs that learn their size piece by piece: worst case up front, or growing reservations."""

from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.reliability.growing_reservations.baseline import WorstCaseBudget
from velopt.reliability.growing_reservations.optimized import GrowingBudget

KIB = 1024


@dataclass(frozen=True)
class Load:
    """The pieces of each job in bytes, the largest a job may be, and the memory for all."""

    jobs: list[list[int]]
    job_limit: int
    memory: int


@dataclass(frozen=True)
class Outcome:
    results: list[int]
    most_at_once: int  #: jobs that held memory at the same time
    turns: int  #: rounds of the event loop until all were done
    peak: int
    memory: int


def _load(jobs: int, *, all_large: bool = False) -> Load:
    """Most jobs stay far below the limit of a job; with ``all_large`` each reaches it."""
    pick, limit = random.Random(jobs), 256 * KIB
    made = []
    for _ in range(jobs):
        if all_large:
            made.append([limit // 4] * 4)
        else:
            made.append([pick.randrange(KIB, limit // 16) for _ in range(pick.randint(2, 6))])
    return Load(made, limit, 4 * limit)


async def _work(load: Load, budget: WorstCaseBudget | GrowingBudget) -> Outcome:
    inside = most = turns = left = 0

    async def job(pieces: list[int]) -> int:
        nonlocal inside, most, left
        async with budget.job() as reservation:
            held: list[bytearray] = []
            for size in pieces:
                if reservation is not None:
                    await reservation.agrow(size)
                if not held:
                    inside += 1
                    most = max(most, inside)
                held.append(bytearray(size))
                await asyncio.sleep(0)
            inside -= 1
            left -= 1
            return sum(map(len, held))

    async def count() -> None:
        nonlocal turns
        while left:
            turns += 1
            await asyncio.sleep(0)

    left = len(load.jobs)
    jobs = [asyncio.create_task(job(pieces)) for pieces in load.jobs]
    counting = asyncio.create_task(count())
    results = await asyncio.gather(*jobs)
    await counting
    return Outcome(results, most, turns, budget.peak, load.memory)


def _worst_case(load: Load) -> Outcome:
    async def run() -> Outcome:
        return await _work(load, WorstCaseBudget(load.memory, job_limit=load.job_limit))

    return asyncio.run(run())


def _growing(load: Load) -> Outcome:
    # The budget leaves one job's worth free, so that both stay within the same memory.
    budget = GrowingBudget(load.memory - load.job_limit, job_limit=load.job_limit)
    return asyncio.run(_work(load, budget))


SUITE = Suite(
    technique="reliability.growing_reservations",
    variants=(Variant("worst case up front", _worst_case), Variant("growing", _growing)),
    datasets={
        "small": lambda: _load(20),
        "medium": lambda: _load(100),
        "large": lambda: _load(100, all_large=True),
    },
    equivalent=lambda expected, result: expected.results == result.results,
    observe=lambda outcome: {
        "most_jobs_at_once": outcome.most_at_once,
        "turns": outcome.turns,
        "peak_share_of_memory": outcome.peak / outcome.memory,
    },
    time_is_secondary=True,
    notes="turns are rounds of the event loop; many jobs that start together fill the budget "
    "and then move one by one, so more turns than worst case mean that it does not pay",
)
