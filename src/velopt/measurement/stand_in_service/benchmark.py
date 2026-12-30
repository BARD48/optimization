"""A polite and an eager client against a mock and against the stand-in, in virtual time."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Protocol

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.measurement.stand_in_service import baseline, optimized

ANSWER = b'{"ok": true}'
CONCURRENCY, PER_WINDOW, WINDOW, LATENCY = 8, 60, 10.0, 1.0


class Service(Protocol):
    async def handle(self, body: bytes) -> optimized.ServiceReply: ...


@dataclass(frozen=True)
class Seen:
    polite: tuple[optimized.ServiceReply, ...]
    eager_refused: int


async def _client(
    service: Service, requests: int, workers: int, pause: float
) -> list[optimized.ServiceReply]:
    """Each worker asks, waits for the answer, pauses and asks again."""
    replies: list[optimized.ServiceReply | None] = [None] * requests
    waiting = iter(range(requests))

    async def work() -> None:
        for number in waiting:
            replies[number] = await service.handle(b"question %d" % number)
            await asyncio.sleep(pause)

    await asyncio.gather(*(work() for _ in range(workers)))
    return [reply for reply in replies if reply is not None]  # all are in


def _both_clients(make: Callable[[Callable[[], float]], Service], requests: int) -> Seen:
    async def run() -> Seen:
        clock = asyncio.get_running_loop().time
        # Four workers with a pause of a second stay below both limits.
        polite = await _client(make(clock), requests, workers=4, pause=1.0)
        eager = await _client(make(clock), requests, workers=12, pause=0.1)
        return Seen(tuple(polite), sum(reply.status != 200 for reply in eager))

    return run_virtual(run(), strict=True)


def _against_mock(requests: int) -> Seen:
    return _both_clients(lambda clock: baseline.FixedReply(ANSWER), requests)


def _against_stand_in(requests: int) -> Seen:
    def make(clock: Callable[[], float]) -> Service:
        return optimized.StandInService(
            lambda body: ANSWER,
            latency=LATENCY,
            concurrency=CONCURRENCY,
            per_window=PER_WINDOW,
            window=WINDOW,
            clock=clock,
        )

    return _both_clients(make, requests)


def same_within_the_limits(expected: Seen, result: Seen) -> bool:
    return expected.polite == result.polite


def _facts(seen: Seen) -> Mapping[str, float]:
    return {"refusals_seen": seen.eager_refused, "requests": len(seen.polite)}


SUITE = Suite(
    technique="measurement.stand_in_service",
    variants=(
        Variant("fixed reply at once", _against_mock),
        Variant("latency and limits", _against_stand_in),
    ),
    datasets={"small": lambda: 100, "medium": lambda: 500, "large": lambda: 2_000},
    equivalent=same_within_the_limits,
    observe=_facts,
    time_is_secondary=True,
    notes="refusals_seen: what the test found out about a client that asks too much",
)
