"""One long loop over records, plain and in slices, next to a task that wants to run often."""

from __future__ import annotations

import asyncio
import hashlib
import time
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import records
from velopt.concurrency.cooperative_slices import baseline, optimized

Rows = list[dict[str, Any]]


@dataclass(frozen=True)
class Outcome:
    results: list[str]
    longest_gap_s: float


def _line(row: dict[str, Any]) -> str:
    text = ";".join(str(value) for value in row.values())
    return f"{text};{hashlib.sha256(text.encode()).hexdigest()}"


async def _sliced(rows: Rows, budget: float) -> list[str]:
    return [_line(row) async for row in optimized.sliced(rows, budget=budget)]


def _watched(work: Callable[[Rows], Coroutine[Any, Any, list[str]]]) -> Callable[[Rows], Outcome]:
    async def main(rows: Rows) -> Outcome:
        task = asyncio.ensure_future(work(rows))
        worst, last = 0.0, time.perf_counter()
        while not task.done():
            await asyncio.sleep(0)
            now = time.perf_counter()
            worst, last = max(worst, now - last), now
        return Outcome(task.result(), worst)

    return lambda rows: asyncio.run(main(rows))


SUITE = Suite(
    technique="concurrency.cooperative_slices",
    variants=(
        Variant("plain loop", _watched(lambda rows: baseline.work_through(_line, rows))),
        Variant("slices of 5 ms", _watched(lambda rows: _sliced(rows, 0.005))),
        Variant("slices of 1 ms", _watched(lambda rows: _sliced(rows, 0.001))),
        Variant("a pause each item", _watched(lambda rows: _sliced(rows, 0))),
    ),
    datasets={
        "small": lambda: records(1_500),
        "medium": lambda: records(10_000),
        "large": lambda: records(20_000),
    },
    equivalent=lambda expected, result: expected.results == result.results,
    observe=lambda outcome: {"longest_gap_ms": round(outcome.longest_gap_s * 1000, 3)},
    time_is_secondary=True,
    notes="longest_gap_ms is how long the event loop could run nothing else, in one run",
)
