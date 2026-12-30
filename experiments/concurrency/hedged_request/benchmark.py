"""Requests to a service that now and then stands still for everybody."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from experiments.concurrency.hedged_request import baseline, optimized
from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual

USUAL, STALL_EVERY, STALL = 0.1, 10.0, 1.5


@dataclass(frozen=True)
class Outcome:
    answers: list[int]
    latencies: list[float]
    sent: int


Request = Callable[..., Awaitable[int]]


def _requests(request: Request) -> Callable[[int], Outcome]:
    async def work(count: int) -> Outcome:
        now, sent = asyncio.get_running_loop().time, 0

        async def service(number: int) -> int:
            """Answers in 0.1 s, but nothing moves in the last 1.5 of every 10 seconds."""
            nonlocal sent
            sent += 1
            await asyncio.sleep(USUAL)
            into = now() % STALL_EVERY
            if into > STALL_EVERY - STALL:
                await asyncio.sleep(STALL_EVERY - into)
            return number * number

        async def one(number: int) -> tuple[int, float]:
            await asyncio.sleep(number * 0.1)
            started = now()
            answer = await request(lambda: service(number), delay=0.3)
            return answer, now() - started

        done = await asyncio.gather(*(one(number) for number in range(count)))
        return Outcome([a for a, _ in done], sorted(t for _, t in done), sent)

    return lambda count: run_virtual(work(count))


SUITE = Suite(
    technique="concurrency.hedged_request",
    variants=(
        Variant("one request", _requests(baseline.one_request)),
        Variant("a second after 0.3 s", _requests(optimized.hedged_request)),
    ),
    datasets={"small": lambda: 120, "medium": lambda: 1200, "large": lambda: 3000},
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {
        "median_s": outcome.latencies[len(outcome.latencies) // 2],
        "p99_s": outcome.latencies[int(len(outcome.latencies) * 0.99)],
        "sent": outcome.sent,
    },
    time_is_secondary=True,
    notes="simulated stalls that hit all requests alike: the second one waits for the same thing",
)
