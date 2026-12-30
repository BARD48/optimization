"""Quick claimers in front of a slow stage; a claim that gets too old has to be made again."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.claim_gate import baseline, optimized

CLAIMERS, PREPARE, WORK, CLAIM_HOLDS = 4, 0.1, 0.5, 30.0

Gate = baseline.AlwaysOpen | optimized.BacklogGate


@dataclass(frozen=True)
class Outcome:
    done: list[int]
    prepared: int
    most_waiting: int
    longest_wait: float


def _work_off(make: Callable[[Callable[[], int]], Gate]) -> Callable[[int], Outcome]:
    async def work(jobs: int) -> Outcome:
        loop = asyncio.get_running_loop()
        source, ready = deque(range(jobs)), deque[tuple[float, int]]()
        arrived, gate = asyncio.Event(), make(lambda: len(ready))
        done: list[int] = []
        prepared = most_waiting = 0
        longest_wait = 0.0

        async def claimer() -> None:
            nonlocal prepared, most_waiting
            while True:
                await gate.ready()
                if not source:
                    await asyncio.sleep(1)
                    continue
                job, claimed_at = source.popleft(), loop.time()
                await asyncio.sleep(PREPARE)
                prepared += 1
                ready.append((claimed_at, job))
                most_waiting = max(most_waiting, len(ready))
                arrived.set()

        async def next_stage() -> None:
            nonlocal longest_wait
            while len(done) < jobs:
                while not ready:
                    arrived.clear()
                    await arrived.wait()
                claimed_at, job = ready.popleft()
                gate.changed()
                waited = loop.time() - claimed_at
                longest_wait = max(longest_wait, waited)
                if waited > CLAIM_HOLDS:  # by now somebody else may have it
                    source.append(job)
                    continue
                await asyncio.sleep(WORK)
                done.append(job)

        claimers = [asyncio.create_task(claimer()) for _ in range(CLAIMERS)]
        await next_stage()
        for task in claimers:
            task.cancel()
        await asyncio.gather(*claimers, return_exceptions=True)
        return Outcome(sorted(done), prepared, most_waiting, longest_wait)

    return lambda jobs: run_virtual(work(jobs))


SUITE = Suite(
    technique="concurrency.claim_gate",
    variants=(
        Variant("always claim", _work_off(lambda backlog: baseline.AlwaysOpen())),
        Variant(
            "look first", _work_off(lambda backlog: optimized.BacklogGate(backlog, high=8, low=4))
        ),
    ),
    datasets={"small": lambda: 100, "medium": lambda: 400, "large": lambda: 1000},
    equivalent=lambda expected, result: expected.done == result.done,
    observe=lambda outcome: {
        "prepared": outcome.prepared,
        "most_waiting": outcome.most_waiting,
        "longest_wait_s": outcome.longest_wait,
    },
    time_is_secondary=True,
    notes=f"{CLAIMERS} claimers; a claim holds {CLAIM_HOLDS:g} simulated seconds and is made again "
    "after that",
)
