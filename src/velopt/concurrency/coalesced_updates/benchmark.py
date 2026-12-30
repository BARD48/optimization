"""A progress view that is drawn for every event, or a few times a second."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.coalesced_updates import baseline, optimized

ROWS = 40


@dataclass(frozen=True)
class Outcome:
    shown: str
    drawn: int


def _draw(progress: tuple[int, ...]) -> str:
    return "\n".join(f"task {n:3} {'#' * (done // 4):25} {done}" for n, done in enumerate(progress))


def _view(make: Callable[[Callable[..., Any]], Any]) -> Callable[[int], Outcome]:
    async def work(events: int) -> Outcome:
        pick, progress = random.Random(events), [0] * ROWS
        shown, drawn = "", 0

        async def draw(state: tuple[int, ...]) -> None:
            nonlocal shown, drawn
            shown = _draw(state)
            drawn += 1

        async with make(draw) as view:
            for _ in range(events):
                row = pick.randrange(ROWS)
                progress[row] = min(100, progress[row] + 1)
                view.update(tuple(progress))
                await asyncio.sleep(pick.random() / 50)
        return Outcome(shown, drawn)

    return lambda events: run_virtual(work(events))


def _coalesced(draw: Callable[..., Any]) -> Any:
    clock = asyncio.get_running_loop().time
    return optimized.Coalescer(draw, interval=0.1, clock=clock)


SUITE = Suite(
    technique="concurrency.coalesced_updates",
    variants=(
        Variant("draw every event", _view(baseline.DeliverAll)),
        Variant("ten times a second", _view(_coalesced)),
    ),
    datasets={"small": lambda: 300, "medium": lambda: 1200, "large": lambda: 3000},
    equivalent=lambda expected, result: expected.shown == result.shown,
    observe=lambda outcome: {"drawn": outcome.drawn},
    notes="about 100 events arrive in a simulated second; the view must end in the same state",
)
