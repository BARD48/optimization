"""Threads that ask one store for many keys, some of them shared; a missing value takes a wait."""

from __future__ import annotations

import random
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from threading import Lock
from typing import Any

from velopt.bench import Suite, Variant
from velopt.concurrency.narrow_lock import baseline, optimized

THREADS = 8


@dataclass(frozen=True)
class Work:
    #: For each thread the keys it asks for, in order.
    requests: list[list[int]]
    seconds: float


@dataclass(frozen=True)
class Outcome:
    values: list[list[str]]
    computed: int
    most_computing: int


def _work(keys: int, each: int, seconds: float) -> Work:
    pick = random.Random(keys)
    weights = [1 / (rank + 1) ** 0.5 for rank in range(keys)]
    return Work([pick.choices(range(keys), weights, k=each) for _ in range(THREADS)], seconds)


def _variant(make: Callable[[], Any]) -> Callable[[Work], Outcome]:
    def run(work: Work) -> Outcome:
        store, count = make(), Lock()
        computed = computing = most = 0

        def compute(key: int) -> str:
            nonlocal computed, computing, most
            with count:
                computed += 1
                computing += 1
                most = max(most, computing)
            time.sleep(work.seconds)  # stands for a file, a query, a call
            with count:
                computing -= 1
            return f"value {key}"

        with ThreadPoolExecutor(THREADS) as pool:
            values = list(
                pool.map(lambda keys: [store.get(key, compute) for key in keys], work.requests)
            )
        return Outcome(values, computed, most)

    return run


SUITE = Suite(
    technique="concurrency.narrow_lock",
    variants=(
        Variant("lock around the work", _variant(baseline.KeyedStore)),
        Variant("lock around the table", _variant(optimized.KeyedStore)),
    ),
    datasets={
        "small": lambda: _work(20, 40, 0.001),
        "medium": lambda: _work(100, 300, 0.002),
        "large": lambda: _work(250, 1000, 0.003),
    },
    equivalent=lambda expected, result: expected.values == result.values,
    observe=lambda outcome: {
        "computed": outcome.computed,
        "most_computing": outcome.most_computing,
    },
    notes="computed above the number of keys is work done twice, the price of the shorter lock",
)
