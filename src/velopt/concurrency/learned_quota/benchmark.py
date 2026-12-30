"""Two services with quotas that nobody told us, called by a constant guess and by learning."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.learned_quota import baseline, optimized

WINDOW, GUESS = 60.0, 30
QUOTAS = {"generous": 120, "strict": 11}

Gate = baseline.GuessedQuota | optimized.LearnedQuota


@dataclass(frozen=True)
class Outcome:
    answers: dict[str, list[int]]
    sent: int
    refused: int
    minutes: float


class Service:
    """Accepts ``quota`` calls in each minute of its own clock, which is half a second ahead."""

    def __init__(self, quota: int) -> None:
        self.quota = quota
        self.minute = self.accepted = self.sent = self.refused = 0

    async def ask(self, number: int, seconds: float) -> int | None:
        self.sent += 1
        minute = int((asyncio.get_running_loop().time() + 0.5) // WINDOW)
        if minute != self.minute:
            self.minute, self.accepted = minute, 0
        if self.accepted >= self.quota:
            self.refused += 1
            await asyncio.sleep(0.05)
            return None
        self.accepted += 1
        await asyncio.sleep(seconds)
        return number * number


def _calls(make: Callable[[Callable[[], float]], Gate]) -> Callable[[int], Outcome]:
    async def work(count: int) -> Outcome:
        loop, pick = asyncio.get_running_loop(), random.Random(count)
        gate, started = make(loop.time), loop.time()
        services = {name: Service(quota) for name, quota in QUOTAS.items()}

        async def call(name: str, number: int, seconds: float) -> int:
            while True:
                while wait := gate.ask(name):
                    await asyncio.sleep(wait)
                answer = await services[name].ask(number, seconds)
                if answer is not None:
                    return answer
                gate.refused(name)

        async def client(name: str, numbers: list[int], answers: list[int]) -> None:
            while numbers:
                number = numbers.pop()
                answers[number] = await call(name, number, pick.uniform(0.2, 1.0))

        # Work in proportion to the quotas, so that both services are busy to the end.
        answers = {name: [0] * (count * quota // 131) for name, quota in QUOTAS.items()}
        waiting = {name: list(range(len(found))) for name, found in answers.items()}
        await asyncio.gather(
            *(client(name, waiting[name], answers[name]) for name in QUOTAS for _ in range(6))
        )
        return Outcome(
            answers,
            sum(service.sent for service in services.values()),
            sum(service.refused for service in services.values()),
            (loop.time() - started) / 60,
        )

    return lambda count: run_virtual(work(count))


SUITE = Suite(
    technique="concurrency.learned_quota",
    variants=(
        Variant(
            f"guess {GUESS}",
            _calls(lambda clock: baseline.GuessedQuota(GUESS, window=WINDOW, clock=clock)),
        ),
        Variant(
            "learn",
            _calls(lambda clock: optimized.LearnedQuota(start=GUESS, window=WINDOW, clock=clock)),
        ),
    ),
    datasets={"small": lambda: 400, "medium": lambda: 2000, "large": lambda: 8000},
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {
        "sent": outcome.sent,
        "refused": outcome.refused,
        "simulated_min": outcome.minutes,
    },
    time_is_secondary=True,
    notes=f"the quotas are {QUOTAS['generous']} and {QUOTAS['strict']} calls a minute; "
    "the minutes are simulated",
)
