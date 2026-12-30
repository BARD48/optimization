"""Pages that are finished at very different times, read in virtual time.

A fixed pause has to be long enough for the slowest page, or it takes unfinished ones. It is that
long here, so that both ways return the same texts; what differs is the time waited.
"""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.bench.virtual_time import run_virtual
from velopt.io.settled_content.baseline import read_after_pause
from velopt.io.settled_content.optimized import wait_for_settled

#: From which second on a page shows what.
Page = list[tuple[float, str]]
PAUSE = 8.0


@dataclass(frozen=True)
class Outcome:
    texts: list[str]
    seconds: float
    readings: int


def _page(number: int, earliest: float, latest: float) -> Page:
    pick = random.Random(number)
    done = pick.uniform(earliest, latest)
    whole = text(60, seed=number % 30)
    half = whole[: len(whole) // 2]
    return [(0.0, "Loading"), (max(0.0, done - 0.3), half), (done, whole)]


def _pages(count: int, earliest: float = 0.3, latest: float = 2.0) -> list[Page]:
    """One page of twenty is slow; its pause in the middle stays short."""
    return [
        _page(n, 6.0, 7.0) if n % 20 == 19 else _page(n, earliest, latest) for n in range(count)
    ]


Reader = Callable[[Callable[[], Coroutine[Any, Any, str]]], Coroutine[Any, Any, str]]


async def _fixed(read: Callable[[], Coroutine[Any, Any, str]]) -> str:
    return await read_after_pause(read, PAUSE)


async def _settled(read: Callable[[], Coroutine[Any, Any, str]]) -> str:
    result = await wait_for_settled(read, busy=lambda seen: seen == "Loading", timeout=PAUSE * 2)
    return result.text


def _with(take: Reader) -> Callable[[list[Page]], Outcome]:
    async def visit(pages: list[Page]) -> Outcome:
        loop = asyncio.get_running_loop()
        texts, readings, began = [], 0, loop.time()
        for page in pages:
            opened = loop.time()

            async def read() -> str:
                nonlocal readings
                readings += 1
                passed = loop.time() - opened  # noqa: B023
                return [shown for at, shown in page if at <= passed][-1]  # noqa: B023

            texts.append(await take(read))
        return Outcome(texts, loop.time() - began, readings)

    return lambda pages: run_virtual(visit(pages))


SUITE = Suite(
    technique="io.settled_content",
    variants=(
        Variant("fixed pause", _with(_fixed)),
        Variant("settled text", _with(_settled)),
    ),
    datasets={
        "small": lambda: _pages(20),
        "medium": lambda: _pages(100),
        "large": lambda: _pages(400),
        "all_late": lambda: _pages(100, PAUSE - 0.3, PAUSE - 0.05),
    },
    equivalent=lambda expected, result: expected.texts == result.texts,
    observe=lambda result: {
        "waited_s": round(result.seconds, 1),
        "readings": result.readings,
    },
    time_is_secondary=True,
    notes="virtual time; in all_late every page needs nearly the whole pause, so nothing is gained",
)
