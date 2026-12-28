"""Objects from a store that takes a moment to answer. Its delay is simulated by a sleep."""

from __future__ import annotations

import asyncio
import random
from collections.abc import AsyncGenerator, Callable
from contextlib import aclosing
from dataclasses import dataclass
from hashlib import sha256

from velopt.bench import Suite, Variant
from velopt.io.windowed_fetch.baseline import fetch_one_by_one
from velopt.io.windowed_fetch.optimized import Item, fetch_ordered

DELAY = 0.002
Objects = dict[int, bytes | None]
Reader = Callable[..., AsyncGenerator[Item[int, bytes], None]]


@dataclass(frozen=True)
class Outcome:
    results: list[tuple[int, str | None]]
    most_held: int


def _objects(count: int) -> Objects:
    """One in ten is missing."""
    pick = random.Random(count)
    return {n: None if n % 10 == 7 else pick.randbytes(50_000) for n in range(count)}


async def _read_all(objects: Objects, reader: Reader) -> Outcome:
    held = most = 0

    async def fetch(key: int) -> bytes:
        nonlocal held, most
        await asyncio.sleep(DELAY)
        found = objects[key]
        if found is None:
            raise KeyError(key)
        held += 1
        most = max(most, held)
        return found

    results: list[tuple[int, str | None]] = []
    async with aclosing(reader(objects, fetch)) as items:
        async for item in items:
            results.append((item.key, sha256(item.value).hexdigest() if item.value else None))
            held -= not item.missing
    return Outcome(results, most)


def _with(reader: Reader) -> Callable[[Objects], Outcome]:
    return lambda objects: asyncio.run(_read_all(objects, reader))


SUITE = Suite(
    technique="io.windowed_fetch",
    variants=(
        Variant("one by one", _with(fetch_one_by_one)),
        Variant("window of 8", _with(fetch_ordered)),
    ),
    datasets={
        "small": lambda: _objects(6),
        "medium": lambda: _objects(24),
        "large": lambda: _objects(60),
    },
    equivalent=lambda expected, result: expected.results == result.results,
    observe=lambda result: {"most_objects_held": result.most_held},
    notes="the store's delay is simulated; the gain grows with it and with the window",
)
