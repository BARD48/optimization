"""A few heavy jobs arrive before many light ones. How long do the light ones wait?

A job's length is a number of turns of the event loop, so the waits are the same on every machine.
"""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.concurrency.two_lanes.baseline import OneLane
from velopt.concurrency.two_lanes.optimized import Lane, TooHeavy, TwoLanes

#: The most turns a job may take in the light lane.
LIGHT_TURNS = 10


@dataclass(frozen=True)
class Job:
    number: int
    turns: int
    looks_heavy: bool


@dataclass(frozen=True)
class Outcome:
    answers: list[int]
    light_waits: list[int]
    all_done: int
    escalated: int


def _jobs(heavy: int, light: int, heavy_turns: int) -> list[Job]:
    """Heavy ones first, then light ones, with a few heavy ones among them that look light."""
    pick = random.Random(light)
    jobs = [Job(number, heavy_turns, True) for number in range(heavy)]
    for number in range(heavy, heavy + light):
        hidden = pick.random() < 0.02
        jobs.append(Job(number, heavy_turns if hidden else pick.randint(1, LIGHT_TURNS), False))
    return jobs


async def _main(lanes: Any, jobs: list[Job]) -> Outcome:
    now, light_waits = 0, []

    async def clock() -> None:
        nonlocal now
        while True:
            now += 1
            await asyncio.sleep(0)

    async def ask(job: Job) -> int:
        async def work(lane: Lane) -> int:
            for turn in range(job.turns):
                if lane == "light" and turn == LIGHT_TURNS:
                    raise TooHeavy
                await asyncio.sleep(0)
            return job.number * 7

        answer = await lanes.run(work, heavy=job.looks_heavy)
        if job.turns <= LIGHT_TURNS:
            light_waits.append(now)
        return answer

    ticking = asyncio.create_task(clock())
    answers = await asyncio.gather(*(ask(job) for job in jobs))
    ticking.cancel()
    return Outcome(answers, sorted(light_waits), now, getattr(lanes, "escalated", 0))


def _variant(make: Callable[[], Any]) -> Callable[[list[Job]], Outcome]:
    return lambda jobs: asyncio.run(_main(make(), jobs))


SUITE = Suite(
    technique="concurrency.two_lanes",
    variants=(
        Variant("one lane of 4", _variant(lambda: OneLane(4))),
        Variant("lanes of 2 + 2", _variant(lambda: TwoLanes(light=2, heavy=2))),
    ),
    datasets={
        "small": lambda: _jobs(6, 60, 150),
        "medium": lambda: _jobs(8, 300, 300),
        "large": lambda: _jobs(10, 1_500, 500),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {
        "light_median": outcome.light_waits[len(outcome.light_waits) // 2],
        "light_worst": outcome.light_waits[-1],
        "all_done": outcome.all_done,
        "escalated": outcome.escalated,
    },
    time_is_secondary=True,
    notes="waits are counted in turns of the event loop, from arrival to answer",
)
