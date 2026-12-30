"""One simulated worker under a steady load of small jobs with some big ones among them.

The waits come from a clock that only the simulation moves, so they are the same on every machine.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.concurrency.smallest_first.baseline import FifoQueue, SmallestFirstQueue
from velopt.concurrency.smallest_first.optimized import AgingQueue


@dataclass(frozen=True)
class Job:
    number: int
    arrives: float
    seconds: float


@dataclass(frozen=True)
class Work:
    jobs: list[Job]
    #: Seconds after which a job goes first, whatever its size.
    patience: float


@dataclass(frozen=True)
class Outcome:
    done: list[int]
    waits: list[float]


def _work(count: int, patience: float) -> Work:
    """The worker can just keep up, so queues build up behind the big jobs and vanish again."""
    pick, now, jobs = random.Random(count), 0.0, []
    for number in range(count):
        now += pick.expovariate(1.0)
        seconds = pick.uniform(20, 60) if pick.random() < 0.009 else pick.uniform(0.1, 1.0)
        jobs.append(Job(number, now, seconds))
    return Work(jobs, patience)


def _variant(make: Callable[[Callable[[], float], float], Any]) -> Callable[[Work], Outcome]:
    def run(work: Work) -> Outcome:
        jobs, now, following = work.jobs, 0.0, 0
        queue = make(lambda: now, work.patience)
        done, waits = [], [0.0] * len(jobs)
        while following < len(jobs) or len(queue):
            if not len(queue):
                now = max(now, jobs[following].arrives)
            while following < len(jobs) and jobs[following].arrives <= now:
                queue.push(jobs[following], jobs[following].seconds)
                following += 1
            job = queue.pop()
            waits[job.number] = now - job.arrives
            now += job.seconds
            done.append(job.number)
        return Outcome(done, waits)

    return run


SUITE = Suite(
    technique="concurrency.smallest_first",
    variants=(
        Variant("first in, first out", _variant(lambda clock, patience: FifoQueue())),
        Variant("strictly by size", _variant(lambda clock, patience: SmallestFirstQueue())),
        Variant(
            "by size, with patience",
            _variant(lambda clock, patience: AgingQueue(patience, clock=clock)),
        ),
    ),
    datasets={
        "small": lambda: _work(2_000, 40),
        "medium": lambda: _work(20_000, 300),
        "large": lambda: _work(50_000, 300),
    },
    equivalent=lambda expected, result: sorted(expected.done) == sorted(result.done),
    observe=lambda outcome: {
        "average_wait_s": round(sum(outcome.waits) / len(outcome.waits), 1),
        "worst_wait_s": round(max(outcome.waits), 1),
    },
    time_is_secondary=True,
    notes="waits are simulated seconds; the measured time is what the queue itself costs",
)
