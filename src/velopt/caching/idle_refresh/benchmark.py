"""An hour of requests on a made-up clock, with quiet minutes in between."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable
from hashlib import blake2b
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.caching.idle_refresh.baseline import OnRequest
from velopt.caching.idle_refresh.optimized import IdleRefresher

LIFETIME = 300.0


class Outcome(NamedTuple):
    answers: list[str]
    waited: int
    loads: int


def make(requests: int, keys: int) -> list[tuple[float, int]]:
    """Requests come in bursts of twenty seconds, followed by forty quiet ones."""
    pick = random.Random(requests)
    trace = []
    for _ in range(requests):
        minute, second = pick.randrange(60), pick.uniform(0, 20)
        trace.append((minute * 60 + second, min(int(pick.paretovariate(0.9)), keys)))
    return sorted(trace)


def _with(create: Callable[..., Any]) -> Callable[[list[tuple[float, int]]], Outcome]:
    async def replay(trace: list[tuple[float, int]]) -> Outcome:
        now, loads = 0.0, 0

        async def load(key: int) -> str:
            nonlocal loads
            loads += 1
            await asyncio.sleep(0)
            return blake2b(b"%d" % key, digest_size=8).hexdigest()

        cache = create(load, lambda: now, lambda: now % 60 >= 20)
        answers, waited, second = [], 0, 0
        for at, key in trace:
            while second < at:  # a round every five seconds
                now = float(second)
                await cache.round()
                second += 5
            now, before = at, loads
            answers.append(await cache.get(key))
            waited += loads > before
        await cache.aclose()
        return Outcome(answers, waited, loads)

    return lambda trace: asyncio.run(replay(trace))


def _on_request(load: Any, clock: Any, is_idle: Any) -> OnRequest[int, str]:
    return OnRequest(load, lifetime=LIFETIME, clock=clock)


def _idle(load: Any, clock: Any, is_idle: Any) -> IdleRefresher[int, str]:
    return IdleRefresher(load, is_idle=is_idle, lifetime=LIFETIME, clock=clock)


SUITE = Suite(
    technique="caching.idle_refresh",
    variants=(
        Variant("on request", _with(_on_request)),
        Variant("ahead, when idle", _with(_idle)),
    ),
    datasets={
        "small": lambda: make(1_000, 50),
        "medium": lambda: make(8_000, 200),
        "large": lambda: make(40_000, 800),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {"callers_waited": outcome.waited, "loads": outcome.loads},
    time_is_secondary=True,
    notes="callers_waited is the point; loads may rise for it, but only in quiet moments",
)
