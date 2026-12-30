"""Many callers of a few groups ask for the same reports, which are made of restricted parts."""

from __future__ import annotations

import random
import zlib
from collections.abc import Callable, Collection
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.caching.source_checked_hits import baseline
from velopt.caching.source_checked_hits.optimized import GuardedCache, SourceReads


class Case(NamedTuple):
    texts: dict[int, bytes]
    readers: dict[int, frozenset[int]]  # source -> groups; without an entry it is public
    reports: dict[int, list[int]]
    requests: list[tuple[int, int]]  # report, caller


class Outcome(NamedTuple):
    answers: list[tuple[int, ...]]
    computed: int


GROUPS = 4


def make(callers: int, requests: int, reports: int = 40, seed: int = 1) -> Case:
    """Caller n belongs to group n modulo four. Three sources in ten are restricted."""
    pick = random.Random(seed)
    texts = {source: pick.randbytes(3_000) for source in range(300)}
    readers = {
        source: frozenset(pick.sample(range(GROUPS), pick.randint(1, 3)))
        for source in texts
        if pick.random() < 0.3
    }
    made = {report: pick.sample(range(300), 12) for report in range(reports)}
    asked = [
        (min(int(pick.paretovariate(1)) - 1, reports - 1), pick.randrange(callers))
        for _ in range(requests)
    ]
    return Case(texts, readers, made, asked)


def _with(create: Callable[..., Any]) -> Callable[[Case], Outcome]:
    def run(case: Case) -> Outcome:
        def may_read(caller: int, sources: Collection[Any]) -> list[Any]:
            group = caller % GROUPS
            return [s for s in sources if s not in case.readers or group in case.readers[s]]

        def answer(report: int, caller: int) -> tuple[int, ...]:
            def compute(reads: SourceReads) -> tuple[int, ...]:
                return tuple(
                    zlib.crc32(case.texts[s]) for s in reads.readable(case.reports[report])
                )

            return cache.get(report, caller, compute)

        cache = create(may_read)
        answers = [answer(report, caller) for report, caller in case.requests]
        return Outcome(answers, cache.stats()["misses"])

    return run


SUITE = Suite(
    technique="caching.source_checked_hits",
    variants=(
        Variant("one cache for each caller", _with(baseline.PerCallerCache)),
        Variant("shared, checked", _with(GuardedCache)),
    ),
    datasets={
        "small": lambda: make(50, 500),
        "medium": lambda: make(500, 5_000),
        "large": lambda: make(5_000, 30_000),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {"computed": outcome.computed},
    notes="every caller gets exactly what they would get alone; rights do not change here",
)
