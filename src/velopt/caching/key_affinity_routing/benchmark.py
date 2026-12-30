"""Replicas with a small cache each, requests for keys of very unequal popularity."""

from __future__ import annotations

import hashlib
import random
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.caching.key_affinity_routing import baseline, optimized

REPLICAS = tuple(f"replica-{n}" for n in range(8))
CACHE = 50
#: requests overlap: each stays open while this many more arrive
OPEN = 16


@dataclass(frozen=True)
class Outcome:
    answers: list[str]
    hits: int
    busiest: int


def _keys(number: int) -> list[str]:
    pick = random.Random(number)
    weights = [1 / (rank + 1) for rank in range(400)]
    return [f"key-{k}" for k in pick.choices(range(400), weights=weights, k=number)]


def _run(make: Callable[[], Any]) -> Callable[[list[str]], Outcome]:
    def run(keys: list[str]) -> Outcome:
        router = make()
        caches: dict[str, OrderedDict[str, str]] = {name: OrderedDict() for name in REPLICAS}
        running: dict[str, int] = dict.fromkeys(REPLICAS, 0)
        waiting: list[Any] = []
        answers, hits, busiest = [], 0, 0
        for key in keys:
            routed = router.route(key)
            replica = routed.__enter__().replica
            waiting.append((routed, replica))
            running[replica] += 1
            busiest = max(busiest, running[replica])
            cache = caches[replica]
            if key in cache:
                hits += 1
                cache.move_to_end(key)
            else:
                cache[key] = hashlib.sha256(key.encode()).hexdigest()
                if len(cache) > CACHE:
                    cache.popitem(last=False)
            answers.append(cache[key])
            if len(waiting) > OPEN:
                done, where = waiting.pop(0)
                done.__exit__(None, None, None)
                running[where] -= 1
        for done, _ in waiting:
            done.__exit__(None, None, None)
        return Outcome(answers, hits, busiest)

    return run


SUITE = Suite(
    technique="caching.key_affinity_routing",
    variants=(
        Variant("round robin", _run(lambda: baseline.RoundRobin(REPLICAS))),
        Variant("by key, bounded", _run(lambda: optimized.AffinityRouter(REPLICAS))),
    ),
    datasets={
        "small": lambda: _keys(500),
        "medium": lambda: _keys(3000),
        "large": lambda: _keys(15000),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {
        "hit_share": outcome.hits / len(outcome.answers),
        "most_open_on_one": outcome.busiest,
    },
    time_is_secondary=True,
    notes="a miss costs a hash here; in a real service it is the work that the cache saves",
)
