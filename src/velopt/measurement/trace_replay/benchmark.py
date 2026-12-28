"""How well would a cache do? The truth is what it does with the real trace.

A cache with room for 60 entries that live for ten minutes is filled by three kinds of load. Time
is made up, so nothing waits.
"""

from __future__ import annotations

import asyncio
import random
from collections import OrderedDict
from collections.abc import Awaitable, Callable, Hashable, Mapping
from dataclasses import dataclass, replace

from velopt.bench import Suite, Variant
from velopt.measurement.trace_replay.baseline import send_shuffled
from velopt.measurement.trace_replay.optimized import TracedRequest, generate_trace, replay_trace

Trace = list[TracedRequest]


class Cache:
    """Keeps the ``size`` keys used last, each for ``lifetime`` seconds of a clock you move."""

    def __init__(self, size: int = 60, lifetime: float = 600) -> None:
        self.size, self.lifetime = size, lifetime
        self.now = 0.0
        self.requests = self.hits = 0
        self._stored: OrderedDict[Hashable, float] = OrderedDict()

    def clock(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.now += seconds

    async def send(self, request: TracedRequest) -> None:
        self.requests += 1
        stored = self._stored.get(request.key)
        if stored is not None and self.now - stored < self.lifetime:
            self.hits += 1
        else:
            self._stored[request.key] = self.now
        self._stored.move_to_end(request.key)
        if len(self._stored) > self.size:
            self._stored.popitem(last=False)


@dataclass(frozen=True)
class Recorded:
    """A trace, and the share of hits that the cache has with it."""

    trace: Trace
    true_hits: float


@dataclass(frozen=True)
class Outcome:
    requests: int
    hit_share: float
    truth: float


async def _true_hits(trace: Trace) -> float:
    cache = Cache()
    for request in trace:
        cache.now = request.at
        await cache.send(request)
    return cache.hits / cache.requests


def _test(load: Callable[[Trace, Cache], Awaitable[object]]) -> Callable[[Recorded], Outcome]:
    async def run(recorded: Recorded) -> Outcome:
        cache = Cache()
        await load(recorded.trace, cache)
        return Outcome(cache.requests, cache.hits / cache.requests, recorded.true_hits)

    return lambda recorded: asyncio.run(run(recorded))


async def small_set(trace: Trace, cache: Cache) -> None:
    await send_shuffled(trace, cache.send)


async def in_order(trace: Trace, cache: Cache) -> None:
    await replay_trace(trace, cache.send, clock=cache.clock, sleep=cache.sleep)


async def out_of_order(trace: Trace, cache: Cache) -> None:
    keys = [request.key for request in trace]
    random.Random(1).shuffle(keys)
    mixed = [replace(request, key=key) for request, key in zip(trace, keys, strict=True)]
    await in_order(mixed, cache)


def record(count: int) -> Recorded:
    trace = generate_trace(
        count, keys=count // 2, identities=count // 10, rate=0.5, skew=0.8, locality=0.4, seed=3
    )
    return Recorded(trace, asyncio.run(_true_hits(trace)))


def _facts(outcome: Outcome) -> Mapping[str, float]:
    return {
        "hit_percent_found": 100 * outcome.hit_share,
        "wrong_by_points": 100 * abs(outcome.hit_share - outcome.truth),
    }


SUITE = Suite(
    technique="measurement.trace_replay",
    variants=(
        Variant("50 requests, shuffled", _test(small_set)),
        Variant("all keys, shuffled", _test(out_of_order)),
        Variant("replayed trace", _test(in_order)),
    ),
    datasets={
        "small": lambda: record(500),
        "medium": lambda: record(3_000),
        "large": lambda: record(12_000),
    },
    equivalent=lambda a, b: a.requests == b.requests,
    observe=_facts,
    time_is_secondary=True,
    notes="the question is how far the hit share found is from that of the real trace",
)
