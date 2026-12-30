"""One client with an adaptive limit against services that refuse for one reason or the other."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.adaptive_limit.optimized import AdaptiveLimit, LimitControl
from velopt.concurrency.refusal_cause import baseline, optimized

WINDOW, CALL_SECONDS = 10.0, 4.0


@dataclass(frozen=True)
class Load:
    jobs: int
    in_a_window: int
    at_a_time: int


@dataclass(frozen=True)
class Outcome:
    answers: list[int]
    seconds: float
    refusals: int
    mean_limit: float


class _Service:
    """Refuses above ``in_a_window`` calls in ten seconds and above ``at_a_time`` parallel ones."""

    def __init__(self, load: Load) -> None:
        self.load, self.running, self.refusals = load, 0, 0
        self.windows: dict[int, int] = {}

    @property
    def taken_in_this_window(self) -> int:
        return self.windows.get(int(asyncio.get_running_loop().time() // WINDOW), 0)

    async def call(self, number: int) -> int | None:
        if (
            self.taken_in_this_window >= self.load.in_a_window
            or self.running >= self.load.at_a_time
        ):
            self.refusals += 1
            return None
        window = int(asyncio.get_running_loop().time() // WINDOW)
        self.windows[window] = self.taken_in_this_window + 1
        self.running += 1
        try:
            await asyncio.sleep(CALL_SECONDS)
        finally:
            self.running -= 1
        return number * number


Judge = baseline.EveryRefusalCounts | optimized.RefusalJudge


def _client(make: Callable[[], Judge]) -> Callable[[list[Load]], list[Outcome]]:
    async def one(load: Load) -> Outcome:
        loop = asyncio.get_running_loop()
        service, judge, limits, began = _Service(load), make(), [], loop.time()
        gate = AdaptiveLimit(LimitControl(32, ceiling=64, window=5.0), clock=loop.time)
        closed_until = 0.0

        async def job(number: int) -> int:
            nonlocal closed_until
            while True:
                async with gate.slot() as slot:
                    while (wait := closed_until - loop.time()) > 0:
                        await asyncio.sleep(wait)
                    limits.append(gate.limit)
                    with judge.watch() as call:
                        answer = await service.call(number)
                        if answer is None:
                            slot.overloaded = call.refused() == "parallel" or None
                            if service.taken_in_this_window >= load.in_a_window:
                                closed_until = loop.time() + WINDOW - loop.time() % WINDOW
                        else:
                            call.answered()
                            slot.overloaded = False
                if answer is not None:
                    return answer
                await asyncio.sleep(1)

        answers = await asyncio.gather(*(job(number) for number in range(load.jobs)))
        return Outcome(answers, loop.time() - began, service.refusals, sum(limits) / len(limits))

    return lambda loads: [run_virtual(one(load)) for load in loads]


def _loads(jobs: int) -> list[Load]:
    return [Load(jobs, in_a_window=60, at_a_time=1000), Load(jobs, in_a_window=10**9, at_a_time=20)]


SUITE = Suite(
    technique="concurrency.refusal_cause",
    variants=(
        Variant("every refusal lowers the limit", _client(baseline.EveryRefusalCounts)),
        Variant(
            "only refusals above the proven number",
            _client(lambda: optimized.RefusalJudge(clock=asyncio.get_running_loop().time)),
        ),
    ),
    datasets={
        "small": lambda: _loads(120),
        "medium": lambda: _loads(600),
        "large": lambda: _loads(2000),
    },
    equivalent=lambda expected, result: (
        [o.answers for o in expected] == [o.answers for o in result]
    ),
    observe=lambda outcomes: {
        f"{name}_{what}": value
        for name, outcome in zip(("rate", "parallel"), outcomes, strict=True)
        for what, value in (
            ("done_after_s", outcome.seconds),
            ("refusals", outcome.refusals),
            ("mean_slots", round(outcome.mean_limit, 1)),
        )
    },
    time_is_secondary=True,
    notes="all seconds are simulated; 'rate' is a service with a limit for each 10 seconds, "
    "'parallel' one with a limit on calls at the same time",
)
