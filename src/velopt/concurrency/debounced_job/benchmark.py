"""Commits to several collections, each of which needs its word statistics brought up to date."""

from __future__ import annotations

import asyncio
import random
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.debounced_job import baseline, optimized


@dataclass(frozen=True)
class Commit:
    collection: str
    text: tuple[str, ...]
    pause: float


@dataclass(frozen=True)
class Outcome:
    statistics: dict[str, list[tuple[str, int]]]
    runs: int


def _commits(count: int) -> list[Commit]:
    """Bursts of commits to five collections, with quiet times in between."""
    pick, pool = random.Random(count), words(count * 8)
    return [
        Commit(
            f"collection {pick.randrange(5)}",
            tuple(pool[number * 8 : number * 8 + 8]),
            pick.choice((0.05, 0.05, 0.05, 0.05, 8.0)),
        )
        for number in range(count)
    ]


def _run(make: Callable[[Callable[..., Any]], Any]) -> Callable[[list[Commit]], Outcome]:
    async def work(commits: list[Commit]) -> Outcome:
        stored: dict[str, list[str]] = {}
        statistics: dict[str, list[tuple[str, int]]] = {}
        runs = 0

        async def recount(collection: str) -> None:
            """Goes over everything that is stored: the cost of this job is the point."""
            nonlocal runs
            runs += 1
            await asyncio.sleep(0.2)
            statistics[collection] = sorted(Counter(stored[collection]).items())

        async with make(recount) as job:
            for commit in commits:
                stored.setdefault(commit.collection, []).extend(commit.text)
                job.event(commit.collection)
                await asyncio.sleep(commit.pause)
        return Outcome(statistics, runs)

    return lambda commits: run_virtual(work(commits))


SUITE = Suite(
    technique="concurrency.debounced_job",
    variants=(
        Variant("a run per commit", _run(baseline.JobPerEvent)),
        Variant("a run per window", _run(lambda job: optimized.DebouncedJob(job, window=5.0))),
    ),
    datasets={
        "small": lambda: _commits(60),
        "medium": lambda: _commits(400),
        "large": lambda: _commits(700),
    },
    equivalent=lambda expected, result: expected.statistics == result.statistics,
    observe=lambda outcome: {"runs": outcome.runs},
    notes="the job really counts words; only the pauses between commits are simulated",
)
