"""More calls than two providers allow in a minute: retry when refused, or wait in line."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.rate_window import baseline, optimized
from velopt.concurrency.rate_window.optimized import QuotaRefused

QUOTA, WINDOW = 30, 60.0


@dataclass(frozen=True)
class Outcome:
    answers: list[tuple[str, int]]
    sent: int
    refused: int
    minutes: float


class Provider:
    """Accepts ``QUOTA`` calls in any ``WINDOW`` seconds and says how long to wait otherwise."""

    def __init__(self) -> None:
        self.accepted: deque[float] = deque(maxlen=QUOTA)
        self.sent = self.refused = 0

    async def ask(self, name: str, number: int) -> tuple[str, int]:
        self.sent += 1
        now = asyncio.get_running_loop().time()
        if len(self.accepted) == QUOTA and now - self.accepted[0] < WINDOW:
            self.refused += 1
            raise QuotaRefused(self.accepted[0] + WINDOW - now)
        self.accepted.append(now)
        await asyncio.sleep(1)
        return name, number


Caller = baseline.RetryWhenRefused | optimized.MinuteQuota


def _calls(make: Callable[[], Caller]) -> Callable[[int], Outcome]:
    async def work(count: int) -> Outcome:
        caller = make()
        providers = {"a": Provider(), "b": Provider()}
        started = asyncio.get_running_loop().time()

        async def one(number: int) -> tuple[str, int]:
            name = "a" if number % 3 else "b"
            return await caller.call(name, lambda: providers[name].ask(name, number))

        answers = await asyncio.gather(*(one(number) for number in range(count)))
        return Outcome(
            answers,
            sum(provider.sent for provider in providers.values()),
            sum(provider.refused for provider in providers.values()),
            (asyncio.get_running_loop().time() - started) / 60,
        )

    return lambda count: run_virtual(work(count))


def _in_line() -> Caller:
    return optimized.MinuteQuota(QUOTA, window=WINDOW, clock=asyncio.get_running_loop().time)


SUITE = Suite(
    technique="concurrency.rate_window",
    variants=(
        Variant("retry when refused", _calls(lambda: baseline.RetryWhenRefused(max_refusals=1000))),
        Variant("wait in line", _calls(_in_line)),
    ),
    datasets={"small": lambda: 150, "medium": lambda: 600, "large": lambda: 1500},
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {
        "sent": outcome.sent,
        "refused": outcome.refused,
        "simulated_min": outcome.minutes,
    },
    time_is_secondary=True,
    notes="30 calls a minute for each of two providers; the minutes are simulated",
)
