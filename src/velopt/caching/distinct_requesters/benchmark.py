"""Many people ask popular questions, and a few ask strange ones again and again."""

from __future__ import annotations

import random
from collections import OrderedDict
from collections.abc import Callable
from hashlib import blake2b
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.caching.distinct_requesters.baseline import AdmitAll
from velopt.caching.distinct_requesters.optimized import AdmitAfterDistinct

CAPACITY = 60


class Asked(NamedTuple):
    key: str
    caller: str


class Outcome(NamedTuple):
    answers: list[str]
    computed: int
    stored: int
    private: int  # stored keys that only one caller had asked for until then


def make(requests: int) -> list[Asked]:
    """Half of the requests are for two hundred shared questions, half for private ones."""
    pick = random.Random(requests)
    made = []
    for _ in range(requests):
        caller = pick.randrange(300)
        if pick.random() < 0.5:
            key = f"shared {min(int(pick.paretovariate(0.9)), 200)}"
        else:
            caller = pick.randrange(20)
            key = f"of {caller}: {pick.randrange(requests // 20)}"
        made.append(Asked(key, f"caller {caller}"))
    return made


def _answer(key: str) -> str:
    digest = key.encode()
    for _ in range(20):
        digest = blake2b(digest * 20, digest_size=16).digest()
    return digest.hex()


def _with(create: Callable[[], Any]) -> Callable[[list[Asked]], Outcome]:
    def run(requests: list[Asked]) -> Outcome:
        gate = create()
        shared: OrderedDict[str, str] = OrderedDict()
        askers: dict[str, set[str]] = {}
        answers, computed, stored, private = [], 0, 0, 0
        for key, caller in requests:
            askers.setdefault(key, set()).add(caller)
            if key in shared:
                shared.move_to_end(key)
                answers.append(shared[key])
                continue
            answers.append(_answer(key))
            computed += 1
            if gate.admit(key, caller):
                stored += 1
                private += len(askers[key]) == 1
                shared[key] = answers[-1]
                if len(shared) > CAPACITY:
                    shared.popitem(last=False)
        return Outcome(answers, computed, stored, private)

    return run


SUITE = Suite(
    technique="caching.distinct_requesters",
    variants=(
        Variant("store at once", _with(AdmitAll)),
        Variant("after three callers", _with(lambda: AdmitAfterDistinct(3))),
    ),
    datasets={
        "small": lambda: make(500),
        "medium": lambda: make(5_000),
        "large": lambda: make(20_000),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {
        "stored": outcome.stored,
        "stored_for_one_caller": outcome.private,
        "computed": outcome.computed,
    },
    time_is_secondary=True,
    notes="stored_for_one_caller counts what a shared cache should not hold; it has room for 60",
)
