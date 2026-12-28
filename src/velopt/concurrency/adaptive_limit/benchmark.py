"""A service whose capacity goes up and down, called through a fixed and an adaptive limit."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.adaptive_limit import baseline, optimized

Gate = baseline.FixedLimit | optimized.AdaptiveLimit


@dataclass(frozen=True)
class Outcome:
    answers: list[int]
    refused: int
    seconds: float


class Service:
    """Answers after 0.1 s. Above its capacity it refuses, which costs the caller 0.2 s."""

    def __init__(self) -> None:
        self.running = 0
        self.refused = 0

    @staticmethod
    def capacity() -> int:
        return 40 if int(asyncio.get_running_loop().time() / 5) % 2 else 8

    async def ask(self, number: int) -> int | None:
        self.running += 1
        try:
            if self.running > self.capacity():
                self.refused += 1
                await asyncio.sleep(0.2)
                return None
            await asyncio.sleep(0.1)
            return number * number
        finally:
            self.running -= 1


def _fixed(limit: int) -> Callable[[], Gate]:
    return lambda: baseline.FixedLimit(limit)


def _adaptive() -> Gate:
    control = optimized.LimitControl(8, ceiling=64, decrease=0.6, window=0.3)
    return optimized.AdaptiveLimit(control, clock=asyncio.get_running_loop().time)


def _calls(make: Callable[[], Gate]) -> Callable[[int], Outcome]:
    async def work(count: int) -> Outcome:
        gate, service = make(), Service()

        async def one(number: int) -> int:
            while True:
                async with gate.slot() as slot:
                    answer = await service.ask(number)
                    slot.overloaded = answer is None
                if answer is not None:
                    return answer

        started = asyncio.get_running_loop().time()
        answers = await asyncio.gather(*(one(number) for number in range(count)))
        return Outcome(answers, service.refused, asyncio.get_running_loop().time() - started)

    return lambda count: run_virtual(work(count))


SUITE = Suite(
    technique="concurrency.adaptive_limit",
    variants=(
        Variant("fixed, 32", _calls(_fixed(32))),
        Variant("fixed, 8", _calls(_fixed(8))),
        Variant("adaptive", _calls(_adaptive)),
    ),
    datasets={"small": lambda: 150, "medium": lambda: 1500, "large": lambda: 4000},
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {"refused": outcome.refused, "simulated_s": outcome.seconds},
    time_is_secondary=True,
    notes="the service takes 8 calls at a time, then 40, changing every 5 simulated seconds; "
    "refused calls are sent again",
)
