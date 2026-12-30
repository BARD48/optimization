"""One worker, a queue by class: bulk jobs make helper calls, urgent jobs make follow-ups."""

from __future__ import annotations

import heapq
import random
from collections.abc import Callable
from dataclasses import dataclass
from itertools import count

from velopt.bench import Suite, Variant
from velopt.concurrency.inherited_priority import baseline, optimized
from velopt.concurrency.inherited_priority.optimized import WorkClass, current_class, work_class

#: name, class of the job, and how many further calls it makes
Job = tuple[str, WorkClass, int]


@dataclass(frozen=True)
class Outcome:
    done: frozenset[str]
    urgent_waits: list[int]
    served: int


def _jobs(number: int) -> list[Job]:
    pick = random.Random(number)
    return [
        (
            f"job{n}",
            WorkClass.URGENT if pick.random() < 0.1 else WorkClass.BULK,
            pick.choice((0, 2, 4)),
        )
        for n in range(number)
    ]


def _run(classify: Callable[[], WorkClass]) -> Callable[[list[Job]], Outcome]:
    def run(jobs: list[Job]) -> Outcome:
        #: class (negated), ticket, name, packed class, makes a call, queued at, urgent at origin
        queue: list[tuple[int, int, str, str, int, int, bool]] = []
        ticket = count()
        tick = 0

        def put(name: str, cls: WorkClass, more: int, urgent: bool) -> None:
            item = (-cls, next(ticket), name, optimized.pack_class(cls), more, tick, urgent)
            heapq.heappush(queue, item)

        done: list[str] = []
        waits: list[int] = []
        waiting = iter(jobs)
        while True:
            # One job arrives each tick and one is served, so the calls pile up behind.
            job = next(waiting, None)
            if job is not None:
                put(*job, job[1] is WorkClass.URGENT)
            if not queue:
                break
            *_, name, packed, more, since, urgent = heapq.heappop(queue)
            tick += 1
            done.append(name)
            if urgent:
                waits.append(tick - since)
            with work_class(optimized.unpack_class(packed)):
                for number in range(more):
                    put(f"{number}-of-{name}", classify(), 0, urgent)
        return Outcome(frozenset(done), waits, len(done))

    return run


SUITE = Suite(
    technique="concurrency.inherited_priority",
    variants=(
        Variant("class named per call", _run(lambda: baseline.class_of_call())),
        Variant("class inherited", _run(current_class)),
    ),
    datasets={
        "small": lambda: _jobs(300),
        "medium": lambda: _jobs(3000),
        "large": lambda: _jobs(20000),
    },
    equivalent=lambda expected, result: expected.done == result.done,
    observe=lambda outcome: {
        "urgent_mean_wait": sum(outcome.urgent_waits) / len(outcome.urgent_waits),
        "jobs": outcome.served,
    },
    time_is_secondary=True,
    notes="ticks that urgent jobs and their follow-ups wait in the queue; lower is better",
)
