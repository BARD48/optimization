"""Greedy tasks that come back at once and patient ones that ask once, around a few slots."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.concurrency.direct_handoff.baseline import CountingSemaphore
from velopt.concurrency.direct_handoff.optimized import HandoffSemaphore

SLOTS = 4


@dataclass(frozen=True)
class Work:
    greedy: int
    rounds: int
    patient: int


@dataclass(frozen=True)
class Outcome:
    done: list[str]
    most_held: int
    overtaken: list[int]


async def _main(limit: Any, work: Work) -> Outcome:
    grants = held = most = 0
    done, overtaken = [], []

    async def use(name: str) -> None:
        nonlocal grants, held, most
        asked, ahead = grants, len(line)
        line.add(name)
        async with limit:
            line.remove(name)
            # Grants since the request, less those who were in line before: the rest jumped it.
            overtaken.append(max(0, grants - asked - ahead))
            grants += 1
            held += 1
            most = max(most, held)
            await asyncio.sleep(0)
            held -= 1
            done.append(name)

    async def greedy(number: int) -> None:
        for turn in range(work.rounds):
            await use(f"greedy {number} {turn}")

    async def patient(number: int) -> None:
        for _ in range(number):
            await asyncio.sleep(0)
        await use(f"patient {number}")

    line: set[str] = set()
    await asyncio.gather(
        *(greedy(number) for number in range(work.greedy)),
        *(patient(number) for number in range(work.patient)),
    )
    return Outcome(sorted(done), most, sorted(overtaken))


def _variant(make: Callable[[], Any]) -> Callable[[Work], Outcome]:
    return lambda work: asyncio.run(_main(make(), work))


SUITE = Suite(
    technique="concurrency.direct_handoff",
    variants=(
        Variant("counter and wake-up", _variant(lambda: CountingSemaphore(SLOTS))),
        Variant("direct hand-over", _variant(lambda: HandoffSemaphore(SLOTS))),
        Variant("asyncio.Semaphore", _variant(lambda: asyncio.Semaphore(SLOTS))),
    ),
    datasets={
        "small": lambda: Work(6, 40, 20),
        "medium": lambda: Work(6, 250, 60),
        "large": lambda: Work(6, 800, 200),
    },
    equivalent=lambda expected, result: (
        expected.done == result.done and max(expected.most_held, result.most_held) <= SLOTS
    ),
    observe=lambda outcome: {"worst_overtaken": outcome.overtaken[-1]},
    time_is_secondary=True,
    notes="worst_overtaken is how many later requests were served before one that waited",
)
