"""Random graphs of steps that wait: in series, and each step as soon as it can start."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.dependency_graph import baseline, optimized
from velopt.concurrency.dependency_graph.optimized import SKIPPED, Step


@dataclass(frozen=True)
class Outcome:
    outputs: dict[str, Any]
    seconds: float


def _step(number: int, seconds: float, skips: bool) -> Callable[..., Awaitable[Any]]:
    async def run(*inputs: int) -> Any:
        await asyncio.sleep(seconds)
        return SKIPPED if skips else (number + 3 * sum(inputs)) % 1_000_003

    return run


def _graph(count: int) -> dict[str, Step]:
    """Each step needs up to three of the twenty steps before it."""
    pick, steps = random.Random(count), {}
    for number in range(count):
        before = range(max(0, number - 20), number)
        needs = pick.sample(before, min(len(before), pick.randrange(4)))
        steps[f"s{number}"] = Step(
            _step(number, pick.uniform(0.1, 1.0), pick.random() < 0.01),
            tuple(f"s{need}" for need in needs),
        )
    return steps


Runner = Callable[..., Awaitable[dict[str, Any]]]


def _run(runner: Runner, limit: int | None = None) -> Callable[[dict[str, Step]], Outcome]:
    async def work(steps: dict[str, Step]) -> Outcome:
        now = asyncio.get_running_loop().time
        started = now()
        outputs = await runner(steps, limit=limit)
        return Outcome(outputs, now() - started)

    return lambda steps: run_virtual(work(steps))


SUITE = Suite(
    technique="concurrency.dependency_graph",
    variants=(
        Variant("in series", _run(baseline.run_graph)),
        Variant("when ready, 4 at a time", _run(optimized.run_graph, 4)),
        Variant("when ready", _run(optimized.run_graph)),
    ),
    datasets={
        "small": lambda: _graph(100),
        "medium": lambda: _graph(1000),
        "large": lambda: _graph(3000),
    },
    equivalent=lambda expected, result: expected.outputs == result.outputs,
    observe=lambda outcome: {"simulated_s": outcome.seconds},
    time_is_secondary=True,
    notes="each step waits 0.1 to 1 simulated second; one in a hundred is skipped",
)
