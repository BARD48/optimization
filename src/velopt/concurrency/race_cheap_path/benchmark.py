"""Lookups where a shortcut is right in part of the cases, and slow in some of the others."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.race_cheap_path import baseline, optimized


@dataclass(frozen=True)
class Lookup:
    answer: int
    shortcut_finds: int | None
    shortcut_s: float
    full_s: float


@dataclass(frozen=True)
class Outcome:
    answers: list[int | None]
    seconds: float
    full_started: int


Race = Callable[..., Awaitable[int | None]]


def _lookups(count: int) -> list[Lookup]:
    pick = random.Random(count)
    made = []
    for _ in range(count):
        answer = pick.randrange(1000)
        found = pick.choices((answer, None, answer + 1), (6, 2, 2))[0]
        made.append(Lookup(answer, found, pick.uniform(0.05, 0.6), pick.uniform(0.8, 1.2)))
    return made


def _full_only(cheap: object, full: Callable[[], Awaitable[int]], verify: object) -> Awaitable[int]:
    return full()


def _run(race: Race) -> Callable[[list[Lookup]], Outcome]:
    async def work(lookups: list[Lookup]) -> Outcome:
        now = asyncio.get_running_loop().time
        started, full_started, answers = now(), 0, []
        for lookup in lookups:

            async def cheap(lookup: Lookup = lookup) -> int | None:
                await asyncio.sleep(lookup.shortcut_s)
                return lookup.shortcut_finds

            async def full(lookup: Lookup = lookup) -> int:
                nonlocal full_started
                full_started += 1
                await asyncio.sleep(lookup.full_s)
                return lookup.answer

            def verify(found: int | None, lookup: Lookup = lookup) -> bool:
                return found == lookup.answer

            answers.append(await race(cheap, full, verify))
        return Outcome(answers, now() - started, full_started)

    return lambda lookups: run_virtual(work(lookups))


SUITE = Suite(
    technique="concurrency.race_cheap_path",
    variants=(
        Variant("shortcut, then full", _run(baseline.race_verified)),
        Variant("full only", _run(_full_only)),
        Variant("race", _run(optimized.race_verified)),
    ),
    datasets={
        "small": lambda: _lookups(50),
        "medium": lambda: _lookups(300),
        "large": lambda: _lookups(1500),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {
        "simulated_s": outcome.seconds,
        "full_started": outcome.full_started,
    },
    time_is_secondary=True,
    notes="the shortcut is right 6 times in 10; the price of the race is full_started",
)
