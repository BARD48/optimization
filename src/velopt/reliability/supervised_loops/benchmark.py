"""Loops that handle an item each second, some of which fail now and then. The clock is virtual."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.reliability.supervised_loops import Supervisor
from velopt.reliability.supervised_loops.baseline import background

Bodies = dict[str, Callable[[], Awaitable[None]]]


@dataclass(frozen=True)
class Plan:
    """For each loop the items at which it fails, once each."""

    seconds: int
    failures: dict[str, set[int]]


@dataclass(frozen=True)
class Outcome:
    handled: dict[str, list[int]]


def _plan(loops: int, seconds: int) -> Plan:
    pick = random.Random(loops)
    return Plan(
        seconds,
        {
            f"loop-{number}": {pick.randrange(seconds) for _ in range(3)} if number % 2 else set()
            for number in range(loops)
        },
    )


def _run(start: Callable[[Bodies], AbstractAsyncContextManager[Any]]) -> Callable[[Plan], Outcome]:
    async def work(plan: Plan) -> Outcome:
        handled: dict[str, list[int]] = {name: [] for name in plan.failures}

        def body(name: str, failing: set[int]) -> Callable[[], Awaitable[None]]:
            items = iter(range(plan.seconds * 2))

            async def loop() -> None:
                for item in items:
                    if item in failing:
                        raise ConnectionError(item)
                    handled[name].append(item)
                    await asyncio.sleep(1)

            return loop

        async with start({name: body(name, set(at)) for name, at in plan.failures.items()}):
            await asyncio.sleep(plan.seconds - 0.5)
        return Outcome(handled)

    def run(plan: Plan) -> Outcome:
        return run_virtual(work(plan))

    return run


def _supervised(bodies: Bodies) -> Supervisor:
    supervisor = Supervisor(first_delay=1, good_run=10)
    for name, body in bodies.items():
        supervisor.add(name, body)
    return supervisor


def nothing_lost(expected: Outcome, result: Outcome) -> bool:
    """What a bare task handled before it died is where the supervised loop begins as well."""
    return expected.handled.keys() == result.handled.keys() and all(
        result.handled[name][: len(items)] == items for name, items in expected.handled.items()
    )


SUITE = Suite(
    technique="reliability.supervised_loops",
    variants=(
        Variant("bare tasks", _run(lambda bodies: background(bodies.values()))),
        Variant("supervisor", _run(_supervised)),
    ),
    datasets={
        "small": lambda: _plan(8, 60),
        "medium": lambda: _plan(20, 300),
        "large": lambda: _plan(40, 600),
    },
    equivalent=nothing_lost,
    observe=lambda outcome: {"items_handled": sum(map(len, outcome.handled.values()))},
    time_is_secondary=True,
    notes="virtual clock; the variant that handles more items also needs more time for them",
)
