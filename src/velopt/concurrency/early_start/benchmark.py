"""Build pages from five slow inputs, one of which needs another and one of which may fail."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.early_start import baseline, optimized


@dataclass(frozen=True)
class Outcome:
    pages: list[tuple[Any, ...]]
    seconds: float


async def _load(name: str, seconds: float, *, fails: bool = False) -> str:
    await asyncio.sleep(seconds)
    if fails:
        raise ConnectionError(name)
    return name


async def _page(scope: Any, number: int) -> tuple[Any, ...]:
    user = scope.start(_load(f"user {number}", 0.2))
    news = scope.start(_load("news", 0.5))
    advert = scope.optional(_load("advert", 0.3, fails=number % 4 == 0), default=None)
    settings = scope.start(_load("settings", 0.1))
    orders = scope.start(_load(f"orders of {await user}", 0.4))
    return await user, await news, await advert, await settings, await orders


def _pages(scope: Callable[[], AbstractAsyncContextManager[Any]]) -> Callable[[int], Outcome]:
    async def work(count: int) -> Outcome:
        now = asyncio.get_running_loop().time
        started, pages = now(), []
        for number in range(count):
            async with scope() as inputs:
                pages.append(await _page(inputs, number))
        return Outcome(pages, now() - started)

    return lambda count: run_virtual(work(count))


SUITE = Suite(
    technique="concurrency.early_start",
    variants=(
        Variant("one after another", _pages(baseline.one_after_another)),
        Variant("started early", _pages(optimized.start_early)),
    ),
    datasets={"small": lambda: 20, "medium": lambda: 200, "large": lambda: 600},
    equivalent=lambda expected, result: expected.pages == result.pages,
    observe=lambda outcome: {"simulated_s": outcome.seconds},
    time_is_secondary=True,
    notes="the pages are built one by one; simulated_s is the waiting for their inputs",
)
