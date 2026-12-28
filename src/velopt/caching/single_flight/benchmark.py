"""Many callers at once, few different questions, behind a cache that is still empty."""

from __future__ import annotations

import asyncio
import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.caching.single_flight import SingleFlight
from velopt.caching.single_flight.baseline import EachForItself


@dataclass(frozen=True)
class Crowd:
    callers: int
    keys: int
    rounds: int  # CPU work of one computation


@dataclass(frozen=True)
class Outcome:
    answers: list[str]
    computed: int


def _with(make: Callable[[], Any]) -> Callable[[Crowd], Outcome]:
    async def serve(crowd: Crowd) -> Outcome:
        flights, cache = make(), {}
        computed = 0

        async def compute(key: int) -> str:
            nonlocal computed
            computed += 1
            await asyncio.sleep(0)  # where a query would wait and the other callers arrive
            cache[key] = hashlib.pbkdf2_hmac("sha256", b"question", b"%d" % key, crowd.rounds).hex()
            return cache[key]

        async def caller(number: int) -> str:
            key = number % crowd.keys
            if key in cache:
                return cache[key]
            return await flights.do(key, lambda: compute(key))

        answers = await asyncio.gather(*(caller(number) for number in range(crowd.callers)))
        return Outcome(list(answers), computed)

    return lambda crowd: asyncio.run(serve(crowd))


SUITE = Suite(
    technique="caching.single_flight",
    variants=(
        Variant("everyone computes", _with(EachForItself)),
        Variant("single flight", _with(SingleFlight)),
    ),
    datasets={
        "small": lambda: Crowd(callers=50, keys=5, rounds=300),
        "medium": lambda: Crowd(callers=500, keys=10, rounds=600),
        "large": lambda: Crowd(callers=1_000, keys=10, rounds=500),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda r: {"computed": r.computed},
    notes="all callers arrive before the first result; spread out in time there is less to share",
)
