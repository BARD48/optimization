"""Counting words: an index answers plain words, a scan answers patterns too."""

from __future__ import annotations

import asyncio
import random
import re
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.concurrency.effort_router import baseline, optimized
from velopt.concurrency.effort_router.optimized import Effort

Choose = Callable[..., Awaitable[Effort]]


@dataclass(frozen=True)
class Task:
    collection: list[str]
    index: Counter[str]
    requests: list[str]


@dataclass(frozen=True)
class Outcome:
    counts: list[int]
    shares: Counter[str]


def _task(size: int, requests: int) -> Task:
    pick, collection = random.Random(size), words(size, seed=3)
    asked = []
    for _ in range(requests):
        word = pick.choice(collection)
        kind = pick.random()
        if kind < 0.15:
            asked.append("")
        elif kind < 0.75:
            asked.append(word)
        else:
            asked.append(word[:2] + "*" if kind < 0.9 else f" {word}")
    return Task(collection, Counter(collection), asked)


async def _decide(request: str) -> tuple[Effort, float]:
    if not request:
        return Effort.NONE, 1.0
    if "*" in request:
        return Effort.DEEP, 1.0
    return Effort.LIGHT, 0.95 if request.isalpha() else 0.5


def _deep(task: Task, request: str) -> int:
    if not request:
        return 0
    parts = [re.escape(part) for part in request.strip().split("*")]
    fits = re.compile(".*".join(parts)).fullmatch
    return sum(1 for word in task.collection if fits(word))


def _answers(choose: Choose) -> Callable[[Task], Outcome]:
    async def answer(task: Task) -> Outcome:
        shares: Counter[str] = Counter()
        counts = []
        for request in task.requests:
            effort = await choose(request, _decide, shares=shares)
            if effort is Effort.NONE:
                counts.append(0)
            elif effort is Effort.LIGHT:
                counts.append(task.index[request])
            else:
                counts.append(_deep(task, request))
        return Outcome(counts, shares)

    return lambda task: asyncio.run(answer(task))


SUITE = Suite(
    technique="concurrency.effort_router",
    variants=(
        Variant("always the thorough way", _answers(baseline.always_deep)),
        Variant("routed by a cheap decision", _answers(optimized.choose_effort)),
    ),
    datasets={
        "small": lambda: _task(2_000, 40),
        "medium": lambda: _task(20_000, 60),
        "large": lambda: _task(100_000, 100),
    },
    equivalent=lambda expected, result: expected.counts == result.counts,
    observe=lambda outcome: {
        name: outcome.shares[name] for name in ("none", "light", "deep", "unsure")
    },
    notes="the light way is only right for plain words; every answer has to equal the thorough one",
)
