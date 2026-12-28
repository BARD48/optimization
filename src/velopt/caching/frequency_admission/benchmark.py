"""Popular items, interrupted by passes over many items that nobody asks for again."""

from __future__ import annotations

import random
from collections.abc import Callable
from hashlib import blake2b
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.caching.frequency_admission.baseline import RecencyCache
from velopt.caching.frequency_admission.optimized import FrequencyCache


class Trace(NamedTuple):
    requests: list[int]
    capacity: int


class Outcome(NamedTuple):
    answers: list[bytes]
    hits: int


def make(requests: int, items: int) -> Trace:
    """Item n is asked for about 1/n as often as the first one. A third of the trace is scans."""
    pick = random.Random(requests)
    weights = [1 / (rank + 1) for rank in range(items)]
    trace: list[int] = []
    once = items
    while len(trace) < requests:
        trace += pick.choices(range(items), weights, k=requests // 15)
        trace += range(once, once + requests // 30)
        once += requests // 30
    return Trace(trace[:requests], items // 20)


def _with(create: Callable[[int], Any]) -> Callable[[Trace], Outcome]:
    def run(trace: Trace) -> Outcome:
        cache = create(trace.capacity)
        answers = []
        for number in trace.requests:
            value = cache.get(number)
            if value is None:
                value = b"%d" % number
                for _ in range(30):  # making a value costs some microseconds
                    value = blake2b(value, digest_size=16).digest()
                cache.set(number, value)
            answers.append(value)
        return Outcome(answers, cache.stats()["hits"])

    return run


SUITE = Suite(
    technique="caching.frequency_admission",
    variants=(
        Variant("take everything", _with(RecencyCache)),
        Variant("only if wanted more", _with(FrequencyCache)),
    ),
    datasets={
        "small": lambda: make(900, 600),
        "medium": lambda: make(15_000, 5_000),
        "large": lambda: make(25_000, 8_000),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {
        "hits": outcome.hits,
        "share_of_hits": round(outcome.hits / len(outcome.answers), 3),
    },
    time_is_secondary=True,
    notes="both caches have the same size; whether the time follows depends on what a miss costs",
)
