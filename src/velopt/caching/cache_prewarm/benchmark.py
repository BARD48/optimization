"""The first requests after a restart, for keys of which a few are asked for most of the time."""

from __future__ import annotations

import asyncio
import hashlib
import random
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.caching.cache_prewarm import Prewarmer
from velopt.caching.cache_prewarm.baseline import MissFilledCache

ROUND_TRIPS = 20  # turns of the event loop until a value is there
MAX_KEYS = 100


@dataclass(frozen=True)
class Restart:
    folder: tempfile.TemporaryDirectory[str]
    requests: list[str]


@dataclass(frozen=True)
class Outcome:
    answers: list[str]
    waited: int
    loads: int


def _requests(count: int, keys: int, seed: int) -> list[str]:
    weights = [1 / (rank + 1) for rank in range(keys)]
    pick = random.Random(seed)
    return pick.choices([f"item {number}" for number in range(keys)], weights, k=count)


def _before_the_restart(data: tuple[int, int]) -> Restart:
    """An earlier run with requests of its own leaves its list behind."""
    folder = tempfile.TemporaryDirectory(prefix="velopt-")

    async def earlier() -> None:
        async def load(key: str) -> None:
            await asyncio.sleep(0)

        async with Prewarmer(Path(folder.name, "keys.json"), load, max_keys=MAX_KEYS) as warmer:
            await warmer.finished()
            for key in _requests(*data, seed=1):
                warmer.used(key)

    asyncio.run(earlier())
    return Restart(folder, _requests(*data, seed=2))


def _with(prewarm: bool) -> Callable[[Restart], Outcome]:
    async def serve(restart: Restart) -> Outcome:
        loads = waited = 0

        async def load(key: str) -> str:
            nonlocal loads
            loads += 1
            for _ in range(ROUND_TRIPS):
                await asyncio.sleep(0)
            return hashlib.sha256(key.encode()).hexdigest()

        cache = MissFilledCache(load)
        path = Path(restart.folder.name, "keys.json")
        warmer = Prewarmer(path, cache.get, max_keys=MAX_KEYS, concurrency=8, per_second=1e6)
        if prewarm:
            warmer.start()
        answers = []
        for key in restart.requests:
            await asyncio.sleep(0)
            waited += key not in cache
            answers.append(await cache.get(key))
            warmer.used(key)
        await warmer.aclose()
        return Outcome(answers, waited, loads)

    return lambda restart: asyncio.run(serve(restart))


SUITE = Suite(
    technique="caching.cache_prewarm",
    variants=(
        Variant(
            "filled by misses",
            _with(prewarm=False),
            setup=_before_the_restart,
            teardown=lambda restart: restart.folder.cleanup(),
        ),
        Variant(
            "most used keys first",
            _with(prewarm=True),
            setup=_before_the_restart,
            teardown=lambda restart: restart.folder.cleanup(),
        ),
    ),
    datasets={
        "small": lambda: (300, 100),
        "medium": lambda: (2_000, 500),
        "large": lambda: (10_000, 2_000),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda r: {"requests_that_waited": r.waited, "loads": r.loads},
    time_is_secondary=True,
    notes="requests arrive while the list is still being loaded, so some of them wait in any case; "
    "the time includes reading and writing the list",
)
