"""Searches in a small index that filters after it has chosen its candidates."""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import partial
from itertools import islice

from velopt.bench import Suite, Variant
from velopt.measurement.underfill_counter import baseline, optimized

ASKED, CANDIDATES = 10, 60


class LateFilterIndex:
    """Looks at the ``CANDIDATES`` best rows of a ranking and filters those by group.

    Group 0 holds every other row, group 7 a handful, and group 8 four rows next to each other.
    """

    def __init__(self, rows: int, seed: int = 1) -> None:
        pick = random.Random(seed)
        weights = [1 / 2**group for group in range(8)]
        self.groups = pick.choices(range(8), weights, k=rows)
        for place in (0, 7, 14, 21):
            self.groups[place] = 8

    def query(self, pick: random.Random) -> tuple[int, int]:
        """Where a search starts, and its group. For group 8 all rows are among the candidates."""
        group = pick.randrange(9)
        return (0 if group == 8 else pick.randrange(len(self.groups))), group

    def search(self, start: int, group: int, limit: int) -> list[int]:
        rows = len(self.groups)
        ranking = ((start + step * 7) % rows for step in range(CANDIDATES))
        return list(islice((row for row in ranking if self.groups[row] == group), limit))

    def count(self, group: int, limit: int) -> int:
        """Exact, by a scan that stops at ``limit``."""
        return sum(1 for _ in islice((g for g in self.groups if g == group), limit))


@dataclass(frozen=True)
class Load:
    index: LateFilterIndex
    queries: list[tuple[int, int]]


@dataclass(frozen=True)
class Answers:
    results: list[list[int]]
    estimate: float
    truth: int


def _load(rows: int, queries: int) -> Load:
    pick, index = random.Random(rows), LateFilterIndex(rows)
    return Load(index, [index.query(pick) for _ in range(queries)])


def _truth(load: Load, results: list[list[int]]) -> int:
    matches = [load.index.count(group, ASKED) for group in range(9)]
    pairs = zip(load.queries, results, strict=True)
    return sum(len(found) < matches[group] for (_, group), found in pairs)


def _with_alarm(load: Load) -> Answers:
    counter, results = baseline.EmptyCounter(), []
    for start, group in load.queries:
        found = load.index.search(start, group, ASKED)
        counter.record(ASKED, len(found))
        results.append(found)
    return Answers(results, counter.empty, _truth(load, results))


def _with_counter(sample: int) -> Callable[[Load], Answers]:
    def run(load: Load) -> Answers:
        counter = optimized.UnderfillCounter(sample=sample, max_checks=1_000_000)
        results = []
        for start, group in load.queries:
            found = load.index.search(start, group, ASKED)
            counter.record(ASKED, len(found), partial(load.index.count, group))
            results.append(found)
        estimate = counter.report().underfilled_estimate or 0.0
        return Answers(results, estimate, _truth(load, results))

    return run


def _facts(answers: Answers) -> Mapping[str, float]:
    return {"underfilled": answers.truth, "counted": round(answers.estimate)}


SUITE = Suite(
    technique="measurement.underfill_counter",
    variants=(
        Variant("alarm if empty", _with_alarm),
        Variant("one check in 10", _with_counter(10)),
        Variant("every check", _with_counter(1)),
    ),
    datasets={
        "small": lambda: _load(2_000, 1_000),
        "medium": lambda: _load(3_000, 2_000),
        "large": lambda: _load(10_000, 3_000),
    },
    equivalent=lambda expected, result: expected.results == result.results,
    observe=_facts,
    time_is_secondary=True,
    notes="underfilled: searches that left out matches; counted: how many of them were noticed or "
    "estimated",
)
