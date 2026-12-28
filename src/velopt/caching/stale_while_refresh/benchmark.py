"""A steady stream of callers over many lifetimes of one value."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.caching.stale_while_refresh import RefreshingValue
from velopt.caching.stale_while_refresh.baseline import ExpiringValue

Load = Callable[[], Awaitable[dict[str, int]]]
CALLERS = 20


@dataclass(frozen=True)
class Outcome:
    answers: list[dict[str, int]]
    waited: int
    loads: int


def _with(make: Callable[[Load, Callable[[], float]], Any]) -> Callable[[int], Outcome]:
    async def serve(seconds: int) -> Outcome:
        now, loads, waited = [0.0], [0, 0], 0  # loads: started, finished
        answers: list[dict[str, int]] = []

        async def load() -> dict[str, int]:
            loads[0] += 1
            for _ in range(3):  # three round trips to a source that did not change
                await asyncio.sleep(0)
            loads[1] += 1
            return {"limit": 7, "size": 3}

        value = make(load, lambda: now[0])

        async def caller() -> None:
            nonlocal waited
            before = loads[1]
            answers.append(await value.get())
            waited += loads[1] > before  # a load ended while this caller was inside

        for _ in range(seconds):
            now[0] += 1
            await asyncio.gather(*(caller() for _ in range(CALLERS)))
        await value.aclose()
        return Outcome(answers, waited, loads[0])

    return lambda seconds: asyncio.run(serve(seconds))


SUITE = Suite(
    technique="caching.stale_while_refresh",
    variants=(
        Variant(
            "load on expiry",
            _with(lambda load, clock: ExpiringValue(load, max_age=10, clock=clock)),
        ),
        Variant(
            "refresh in background",
            _with(lambda load, clock: RefreshingValue(load, fresh_for=8, max_age=20, clock=clock)),
        ),
    ),
    datasets={"small": lambda: 50, "medium": lambda: 500, "large": lambda: 2_500},
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda r: {"callers_that_waited": r.waited, "loads": r.loads},
    time_is_secondary=True,
    notes="the source does not change here, so both variants return equal values; what counts is "
    "how many callers had to wait for a load",
)
