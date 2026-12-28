"""Stops with healthy, failing and hanging steps, on an event loop whose clock jumps ahead."""

from __future__ import annotations

import asyncio
import contextlib
import random
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.reliability.graceful_shutdown import Shutdown
from velopt.reliability.graceful_shutdown.baseline import close_all

BUDGET = 25.0


@dataclass(frozen=True)
class Step:
    name: str
    seconds: float
    fails: bool = False


@dataclass(frozen=True)
class Outcome:
    """Per stop: the steps that ended before the process would have been killed."""

    closed: list[list[str]]
    steps: int


def _stops(count: int) -> list[list[Step]]:
    """One third is healthy, one third has a failing step, one third a step that hangs."""
    pick = random.Random(count)
    stops = []
    for number in range(count):
        steps = [Step(f"step-{i}", round(pick.uniform(0.01, 0.5), 3)) for i in range(8)]
        victim = pick.randrange(6)
        if number % 3 == 1:
            steps[victim] = Step(f"step-{victim}", 0.1, fails=True)
        elif number % 3 == 2:
            steps[victim] = Step(f"step-{victim}", 3600.0)
        stops.append(steps)
    return stops


Closers = list[tuple[str, Callable[[], Awaitable[None]]]]


async def _usual(closers: Closers) -> None:
    with contextlib.suppress(ConnectionError):
        await close_all(close for _, close in closers)


async def _phases(closers: Closers) -> None:
    shutdown = Shutdown(BUDGET)
    for name, close in closers:
        shutdown.add(name, close, timeout=3.0)
    await shutdown.run()


def _run(stop: Callable[[Closers], Awaitable[None]]) -> Callable[[list[list[Step]]], Outcome]:
    async def one(steps: list[Step]) -> list[str]:
        loop, closed = asyncio.get_running_loop(), []
        start = loop.time()

        def closer(step: Step) -> Callable[[], Awaitable[None]]:
            async def close() -> None:
                await asyncio.sleep(step.seconds)
                if step.fails:
                    raise ConnectionError(step.name)
                if loop.time() - start <= BUDGET:
                    closed.append(step.name)

            return close

        await stop([(step.name, closer(step)) for step in steps])
        return closed

    async def every(stops: list[list[Step]]) -> Outcome:
        return Outcome([await one(steps) for steps in stops], sum(map(len, stops)))

    def run(stops: list[list[Step]]) -> Outcome:
        return run_virtual(every(stops))

    return run


def nothing_lost(expected: Outcome, result: Outcome) -> bool:
    """Whatever the usual way closed in time must be closed in time, in the same order."""
    return len(expected.closed) == len(result.closed) and all(
        [name for name in ours if name in theirs] == theirs
        for theirs, ours in zip(expected.closed, result.closed, strict=True)
    )


SUITE = Suite(
    technique="reliability.graceful_shutdown",
    variants=(
        Variant("one close after the other", _run(_usual)),
        Variant("phases with a budget", _run(_phases)),
    ),
    datasets={
        "small": lambda: _stops(9),
        "medium": lambda: _stops(60),
        "large": lambda: _stops(300),
    },
    equivalent=nothing_lost,
    observe=lambda outcome: {
        "closed_in_time": sum(map(len, outcome.closed)),
        "steps": outcome.steps,
    },
    time_is_secondary=True,
    notes="virtual clock: the wall time is only the work of the bookkeeping",
)
