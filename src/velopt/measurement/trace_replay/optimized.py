"""Test with requests in the order, with the gaps and with the variety of real use.

A load test that sends the same fifty questions in random order fills every cache in a second and
then measures the cache. Real use has thousands of different keys, of which a few are popular; a
question is often repeated within minutes and seldom after a week. All three decide how well a cache
does. A recorded trace has them. Where none may be used, one can be generated with stated numbers.
"""

from __future__ import annotations

import asyncio
import math
import random
import time
from collections.abc import Awaitable, Callable, Hashable, Sequence
from dataclasses import dataclass, field
from itertools import accumulate, pairwise
from statistics import median


@dataclass(frozen=True)
class TracedRequest:
    """A request of ``identity`` for ``key``, ``at`` seconds on the clock of the recording."""

    at: float
    identity: Hashable
    key: Hashable


@dataclass(frozen=True)
class KeySpace:
    """The properties of a trace that decide how well caches do.

    ``repeat_share`` is the share of requests whose key occurred before. ``repeat_distance`` is the
    median number of requests from one use of a key to the next, ``None`` without repeats: a cache
    that holds far fewer entries than that rarely helps.
    """

    requests: int
    identities: int
    keys: int
    repeat_share: float
    repeat_distance: float | None


@dataclass(frozen=True)
class ReplayReport:
    """``space`` describes what was sent: compare it with the :func:`key_space` you wanted.

    ``errors`` counts failed requests by exception type. ``latest_start`` is how late a request was
    started at worst; if it is not small, the gaps of the trace were not kept.
    """

    space: KeySpace
    seconds: float
    latest_start: float
    errors: dict[str, int] = field(default_factory=dict)


def key_space(trace: Sequence[TracedRequest]) -> KeySpace:
    """Count identities, keys and repeats of a trace in one pass."""
    last: dict[Hashable, int] = {}
    distances = []
    for number, request in enumerate(trace):
        if request.key in last:
            distances.append(number - last[request.key])
        last[request.key] = number
    return KeySpace(
        requests=len(trace),
        identities=len({request.identity for request in trace}),
        keys=len(last),
        repeat_share=len(distances) / len(trace) if trace else 0.0,
        repeat_distance=median(distances) if distances else None,
    )


def _draw(pick: random.Random, count: int, different: int, skew: float) -> list[int]:
    """``count`` numbers below ``different``, each at least once, the rest by popularity."""
    weights = list(accumulate((rank + 1) ** -skew for rank in range(different)))
    extra = pick.choices(range(different), cum_weights=weights, k=count - different)
    drawn = [*range(different), *extra]
    pick.shuffle(drawn)
    return drawn


def generate_trace(
    count: int,
    *,
    keys: int,
    identities: int,
    rate: float,
    skew: float = 1.0,
    locality: float = 0.0,
    recent: int = 50,
    seed: int = 0,
) -> list[TracedRequest]:
    """A made-up trace with exactly ``keys`` different keys and ``identities`` identities.

    Popularity falls with rank to the power of ``skew`` (0: all alike). With probability
    ``locality`` a repeat takes a key from the last ``recent`` requests instead. Requests arrive at
    random, ``rate`` per second on average. The same arguments give the same trace.
    """
    if not (1 <= keys <= count and 1 <= identities <= count):
        raise ValueError("keys and identities must be between 1 and count")
    if not (rate > 0 and skew >= 0 and 0 <= locality <= 1 and recent >= 1):
        raise ValueError("rate and recent must be positive, skew not negative, locality a share")
    pick = random.Random(seed)
    chosen = _draw(pick, count, keys, skew)
    people = _draw(pick, count, identities, skew)
    seen: set[int] = set()
    trace: list[TracedRequest] = []
    now = 0.0
    for number, (key, identity) in enumerate(zip(chosen, people, strict=True)):
        if key in seen and pick.random() < locality:
            key = chosen[pick.randrange(max(0, number - recent), number)]
            chosen[number] = key
        seen.add(key)
        trace.append(TracedRequest(now, identity, key))
        now += pick.expovariate(rate)
    return trace


async def replay_trace(
    trace: Sequence[TracedRequest],
    send: Callable[[TracedRequest], Awaitable[object]],
    *,
    speed: float = 1.0,
    max_in_flight: int = 1000,
    clock: Callable[[], float] = time.perf_counter,
    sleep: Callable[[float], Awaitable[object]] = asyncio.sleep,
) -> ReplayReport:
    """Send the requests in their order and with their gaps, whether or not answers have come.

    ``speed=10`` divides all gaps by ten: order and repeats stay, but expiry times in the system
    are not scaled. At most ``max_in_flight`` requests are open; beyond that they start late.
    An exception of ``send`` is counted. Cancelling this coroutine cancels all open requests.
    Raises ``ValueError`` if the times of the trace go backwards.
    """
    if not (speed > 0 and math.isfinite(speed)) or max_in_flight < 1:
        raise ValueError("speed must be a positive number and max_in_flight at least 1")
    if any(after.at < before.at for before, after in pairwise(trace)):
        raise ValueError("the trace is not in the order of time")
    errors: dict[str, int] = {}
    places = asyncio.Semaphore(max_in_flight)

    async def one(request: TracedRequest) -> None:
        try:
            await send(request)
        except Exception as error:
            kind = type(error).__name__
            errors[kind] = errors.get(kind, 0) + 1
        finally:
            places.release()

    latest_start, began = 0.0, clock()
    async with asyncio.TaskGroup() as tasks:
        for request in trace:
            due = began + (request.at - trace[0].at) / speed
            await asyncio.sleep(0)  # also when requests are late: let the open ones move
            while (early := due - clock()) > 0:
                await sleep(early)
            await places.acquire()
            latest_start = max(latest_start, clock() - due)
            tasks.create_task(one(request))
    return ReplayReport(key_space(trace), clock() - began, latest_start, errors)
