"""Workers that sometimes die in the middle of a job, and one restart of the whole service."""

from __future__ import annotations

import random
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from velopt.bench import Suite, Variant
from velopt.reliability.leased_jobs import JobStore
from velopt.reliability.leased_jobs.baseline import MemoryQueue


@dataclass(frozen=True)
class Outcome:
    results: dict[int, int]
    jobs: int


class _Clock:
    now = 1000.0

    def __call__(self) -> float:
        return self.now


def _work(
    jobs: list[int], open_queue: Callable[[_Clock], Any], restart: Callable[[Any], Any]
) -> Any:
    """Work until nothing comes any more. Every eighth worker dies; the clock never waits."""
    pick, clock = random.Random(len(jobs)), _Clock()
    queue = open_queue(clock)
    for value in jobs:
        queue.put(value)
    empty = taken = 0
    while empty < 2:
        job = queue.take()
        if job is None:
            empty += 1
            clock.now += 61  # longer than a loan
            continue
        empty = 0
        taken += 1
        if taken == len(jobs) // 2:
            queue = restart(queue)  # the whole service goes down with this job in its hands
        elif pick.random() >= 1 / 8:
            queue.finish(job, job.payload * 2)
    return queue


def _memory(jobs: list[int]) -> Outcome:
    def restart(old: MemoryQueue) -> MemoryQueue:
        new = MemoryQueue()
        new.results = old.results  # what was finished has long been delivered
        return new

    return Outcome(_work(jobs, lambda clock: MemoryQueue(), restart).results, len(jobs))


def _durable(jobs: list[int]) -> Outcome:
    with tempfile.TemporaryDirectory() as folder:
        clocks: list[_Clock] = []

        def open_store(clock: _Clock) -> JobStore:
            clocks.append(clock)
            return JobStore(Path(folder) / "jobs.db", max_stalls=20, clock=clock)

        def restart(old: JobStore) -> JobStore:
            old.close()
            return open_store(clocks[0])

        with _work(jobs, open_store, restart) as store:
            states = {number: store.status(number) for number in range(1, len(jobs) + 1)}
    return Outcome({n: s.result for n, s in states.items() if s.state == "done"}, len(jobs))


SUITE = Suite(
    technique="reliability.leased_jobs",
    variants=(Variant("queue in memory", _memory), Variant("leased rows", _durable)),
    datasets={
        "small": lambda: list(range(8)),
        "medium": lambda: list(range(25)),
        "large": lambda: list(range(80)),
    },
    # Whatever the queue in memory finished must be finished with the same result.
    equivalent=lambda expected, result: expected.results.items() <= result.results.items(),
    observe=lambda outcome: {"finished": len(outcome.results), "jobs": outcome.jobs},
    time_is_secondary=True,
    notes="every step of a leased job is a transaction on the disk; that is what it costs",
)
