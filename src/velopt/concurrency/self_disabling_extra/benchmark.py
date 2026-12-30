"""Texts with live previews on a service that takes one call at a time and has slow hours."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.self_disabling_extra import baseline, optimized

Extras = baseline.AlwaysExtra | optimized.OptionalExtra


@dataclass(frozen=True)
class Outcome:
    final: list[str]
    previews: int
    fast_hours_ms: float
    slow_hours_ms: float


class Service:
    """Works on one call after the other. A call that was given up is worked on all the same."""

    def __init__(self) -> None:
        self.busy_until = 0.0
        self.slowness = 1

    async def answer(self, text: str, seconds: float) -> str:
        loop = asyncio.get_running_loop()
        self.busy_until = max(loop.time(), self.busy_until) + seconds * self.slowness
        await asyncio.sleep(self.busy_until - loop.time())
        return text.upper()


def _write(make: Callable[[Callable[[], float]], Extras]) -> Callable[[int], Outcome]:
    async def work(count: int) -> Outcome:
        loop, service = asyncio.get_running_loop(), Service()
        extras = make(loop.time)
        previews, final = 0, []
        waits: dict[bool, list[float]] = {False: [], True: []}
        for number in range(count):
            slow = number * 4 // count % 2 == 1  # fast, slow, fast, slow
            service.slowness = 12 if slow else 1
            shown: list[str] = []
            view = extras.view("service", shown.append)
            text = f"text {number}"
            for length in range(1, len(text)):  # somebody is still writing
                view.offer(partial(service.answer, text[:length], 0.1))
                await asyncio.sleep(0.3)
            began = loop.time()
            await view.finish(partial(service.answer, text, 0.2))
            waits[slow].append(loop.time() - began)
            final.append(shown[-1])
            previews += len(shown) - 1
            await asyncio.sleep(3)
        fast_ms, slow_ms = (1000 * sum(waits[one]) / len(waits[one]) for one in (False, True))
        return Outcome(final, previews, fast_ms, slow_ms)

    return lambda count: run_virtual(work(count))


SUITE = Suite(
    technique="concurrency.self_disabling_extra",
    variants=(
        Variant("always on", _write(lambda clock: baseline.AlwaysExtra())),
        Variant(
            "off when slow",
            _write(lambda clock: optimized.OptionalExtra(fast=1, again_after=60, clock=clock)),
        ),
    ),
    datasets={"small": lambda: 40, "medium": lambda: 160, "large": lambda: 480},
    equivalent=lambda expected, result: expected.final == result.final,
    observe=lambda outcome: {
        "previews": outcome.previews,
        "main_ms_fast_hours": outcome.fast_hours_ms,
        "main_ms_slow_hours": outcome.slow_hours_ms,
    },
    time_is_secondary=True,
    notes="simulated; the main call alone takes 200 ms in the fast hours and 2400 ms in the slow",
)
