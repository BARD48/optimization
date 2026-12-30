"""A long stream of lookups, a few keys popular and most asked for once."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.caching.ttl_cache import TTLCache
from velopt.caching.ttl_cache.baseline import DictCache

TTL = 500.0


@dataclass(frozen=True)
class Outcome:
    answers: list[str]
    computed: int
    most_entries: int


def lookups(count: int, seed: int = 1) -> list[int]:
    pick = random.Random(seed)
    return [
        pick.randrange(20) if pick.random() < 0.7 else 100 + pick.randrange(count)
        for _ in range(count)
    ]


def _through(make: Callable[[Callable[[], float]], Any]) -> Callable[[list[int]], Outcome]:
    def run(keys: list[int]) -> Outcome:
        tick = [0.0]
        cache = make(lambda: tick[0])
        answers, computed, most = [], 0, 0
        for number, key in enumerate(keys):
            tick[0] = float(number)
            answer = cache.get(key)
            if answer is None:
                answer = f"answer {key}"
                computed += 1
                cache.set(key, answer)
            answers.append(answer)
            if number % 100 == 0:
                most = max(most, len(cache))
        return Outcome(answers, computed, max(most, len(cache)))

    return run


SUITE = Suite(
    technique="caching.ttl_cache",
    variants=(
        Variant("dictionary with expiry", _through(lambda clock: DictCache(TTL, clock=clock))),
        Variant("bounded, 128 entries", _through(lambda clock: TTLCache(128, TTL, clock=clock))),
    ),
    datasets={
        "small": lambda: lookups(2_000),
        "medium": lambda: lookups(20_000),
        "large": lambda: lookups(200_000),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda r: {"most_entries": r.most_entries, "computed": r.computed},
    time_is_secondary=True,
    notes="the point is most_entries: the dictionary keeps keys that nobody asks for again",
)
