"""One stall that lets other threads run and two that do not, seen by both kinds of watcher."""

from __future__ import annotations

import asyncio
import tempfile
import time
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.measurement.native_hang_dump import baseline, optimized
from velopt.measurement.native_hang_dump.example import letters_for, match_that_backtracks

TIMEOUT = 0.05


@dataclass(frozen=True)
class Load:
    seconds: float
    holds_the_lock: bool


@dataclass(frozen=True)
class Watched:
    done: bool
    named_while_hanging: bool


@lru_cache
def _letters(seconds: float) -> int:
    return letters_for(seconds)


def stall(load: Load) -> None:
    if load.holds_the_lock:
        match_that_backtracks(_letters(load.seconds))
    else:
        time.sleep(load.seconds)


async def _watched(load: Load) -> Watched:
    async with baseline.WatcherThread(timeout=TIMEOUT, interval=0.005) as watcher:
        await asyncio.sleep(0.02)
        start = time.perf_counter()
        stall(load)
        held = time.perf_counter() - start
        await asyncio.sleep(0.02)
    # A look at the very end, when the lock is free again, is not a look at the hang.
    early = any("stall" in names and at - start < 0.75 * held for at, names in watcher.seen)
    return Watched(True, early)


async def _dumped(load: Load) -> Watched:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "hang.txt"
        async with optimized.HangDump(path, timeout=TIMEOUT, interval=0.01):
            await asyncio.sleep(0.02)
            stall(load)
            await asyncio.sleep(0.02)
        # The timer fires only while the loop is away, so what it wrote was written during the hang.
        return Watched(True, "in stall" in path.read_text(errors="replace"))


def _prepared(load: Load) -> Load:
    """Finding the number of letters is work of its own and must not count as the stall."""
    if load.holds_the_lock:
        _letters(load.seconds)
    return load


def _facts(watched: Watched) -> Mapping[str, float]:
    return {"named_while_hanging": float(watched.named_while_hanging)}


SUITE = Suite(
    technique="measurement.native_hang_dump",
    variants=(
        Variant("watcher thread", lambda load: asyncio.run(_watched(load)), setup=_prepared),
        Variant("native dump", lambda load: asyncio.run(_dumped(load)), setup=_prepared),
    ),
    datasets={
        "small": lambda: Load(0.2, holds_the_lock=False),
        "medium": lambda: Load(0.2, holds_the_lock=True),
        "large": lambda: Load(0.6, holds_the_lock=True),
    },
    equivalent=lambda a, b: a.done == b.done,
    observe=_facts,
    time_is_secondary=True,
    notes="small sleeps and lets the watcher run; the others keep the interpreter's lock",
)
