"""Bulk work on many keys, and people who ask for some of these keys meanwhile."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.concurrency.promote_awaited.baseline import UniqueQueue
from velopt.concurrency.promote_awaited.optimized import PromotingQueue


@dataclass(frozen=True)
class Work:
    keys: int
    #: After how many finished entries somebody asks, and for which key.
    asked: list[tuple[int, int]]


@dataclass(frozen=True)
class Outcome:
    results: dict[int, int]
    waits: list[int]
    runs: int


def _work(keys: int) -> Work:
    pick = random.Random(keys)
    asked = [(pick.randrange(keys), pick.randrange(keys)) for _ in range(keys // 50)]
    return Work(keys, sorted(asked))


def _variant(make: Callable[[], Any]) -> Callable[[Work], Outcome]:
    def run(work: Work) -> Outcome:
        queue, results, runs = make(), {}, 0
        for key in range(work.keys):
            queue.add(key, key * 3)
        following, waits = 0, []
        asked_at: dict[int, int] = {}
        while len(queue):
            while following < len(work.asked) and work.asked[following][0] <= runs:
                key = work.asked[following][1]
                following += 1
                if key in results:
                    waits.append(0)  # it was ready before anybody asked
                else:
                    queue.add(key, key * 3, awaited=True)
                    asked_at.setdefault(key, runs)
            key, item = queue.pop()
            results[key] = item + 1
            queue.done(key)
            runs += 1
            if key in asked_at:
                waits.append(runs - asked_at[key])
        return Outcome(results, sorted(waits), runs)

    return run


SUITE = Suite(
    technique="concurrency.promote_awaited",
    variants=(
        Variant("second request ignored", _variant(UniqueQueue)),
        Variant("second request promotes", _variant(PromotingQueue)),
    ),
    datasets={
        "small": lambda: _work(5_000),
        "medium": lambda: _work(50_000),
        "large": lambda: _work(150_000),
    },
    equivalent=lambda expected, result: (
        expected.results == result.results and expected.runs == result.runs
    ),
    observe=lambda outcome: {
        "worst_wait": outcome.waits[-1],
        "average_wait": round(sum(outcome.waits) / len(outcome.waits), 1),
        "runs": outcome.runs,
    },
    time_is_secondary=True,
    notes="waits are counted in finished entries, from the request to its result",
)
