"""Requests after each answer against requests on schedule, on a server that stalls once.

Everything runs in virtual time: the event loop's clock jumps to the next timer.
"""

from __future__ import annotations

import asyncio
import math
import statistics
from collections.abc import Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.measurement.open_loop import baseline, optimized

SERVICE, GAP = 1.0, 2.0


class Server:
    """Answers one request at a time and stands still once, ``stall_after`` seconds from now."""

    def __init__(self, stall_after: float, stall: float) -> None:
        self.stall_start = asyncio.get_running_loop().time() + stall_after
        self.stall_end = self.stall_start + stall
        self.one_at_a_time = asyncio.Lock()

    async def answer(self, number: int) -> int:
        async with self.one_at_a_time:
            now = asyncio.get_running_loop().time()
            if self.stall_start <= now < self.stall_end:
                await asyncio.sleep(self.stall_end - now)
            await asyncio.sleep(SERVICE)
        return number


@dataclass(frozen=True)
class Scenario:
    requests: int
    stall: float


@dataclass(frozen=True)
class Outcome:
    healthy: tuple[float, ...]
    stalled: tuple[float, ...]

    @property
    def p99(self) -> float:
        ordered = sorted(self.stalled)
        return ordered[math.ceil(0.99 * len(ordered)) - 1]


def after_each_answer(scenario: Scenario) -> Outcome:
    def run(stall: float) -> tuple[float, ...]:
        async def work() -> list[float]:
            clock = asyncio.get_running_loop().time
            server = Server(scenario.requests / 2, stall)
            return await baseline.run_load(server.answer, scenario.requests, clock)

        return tuple(run_virtual(work(), strict=True))

    return Outcome(run(0.0), run(scenario.stall))


def on_schedule(scenario: Scenario) -> Outcome:
    def run(stall: float) -> tuple[float, ...]:
        async def work() -> optimized.LoadResult:
            clock = asyncio.get_running_loop().time
            server = Server(scenario.requests / 2, stall)
            return await optimized.run_open_loop(
                server.answer, rate=1 / GAP, requests=scenario.requests, clock=clock
            )

        return tuple(run_virtual(work(), strict=True).latencies)

    return Outcome(run(0.0), run(scenario.stall))


def same_when_healthy(expected: Outcome, result: Outcome) -> bool:
    """Without a stall there is no queue, and both must measure the server's own second."""
    return all(
        len(outcome.healthy) == len(expected.healthy)
        and abs(statistics.median(outcome.healthy) - SERVICE) < 0.05
        for outcome in (expected, result)
    )


def _facts(outcome: Outcome) -> Mapping[str, float]:
    return {"p99_s": round(outcome.p99, 1), "worst_s": round(max(outcome.stalled), 1)}


SUITE = Suite(
    technique="measurement.open_loop",
    variants=(
        Variant("next after the answer", after_each_answer),
        Variant("on schedule", on_schedule),
    ),
    datasets={
        "small": lambda: Scenario(200, 50.0),
        "medium": lambda: Scenario(1_000, 250.0),
        "large": lambda: Scenario(2_000, 500.0),
    },
    equivalent=same_when_healthy,
    observe=_facts,
    time_is_secondary=True,
    notes="p99_s: what each way reports, in simulated seconds, for a server that stands still once",
)
