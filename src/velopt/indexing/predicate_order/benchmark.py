"""Records filtered by three conditions, the expensive one written first."""

from __future__ import annotations

import re
from collections.abc import Callable
from functools import partial
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.bench.data import records
from velopt.indexing.predicate_order import baseline
from velopt.indexing.predicate_order.optimized import PredicateChain, cheapest_first

Row = dict[str, Any]

# Two words with an "a" and at most two words between them: cheap to write, not cheap to run.
_NOTE = re.compile(r"\b\w*a\w*\b(?:\W+\w+){0,2}\W+\w*a\w*\b.*\bba")


class Filtered(NamedTuple):
    rows: list[int]
    note_searches: int


class Conditions:
    """The predicates of one run, with a count of the expensive calls."""

    def __init__(self) -> None:
        self.note_searches = 0

    def note(self, row: Row) -> bool:
        self.note_searches += 1
        return _NOTE.search(row["note"]) is not None

    def active(self, row: Row) -> bool:
        return row["active"]

    def group(self, row: Row) -> bool:
        return row["group"] == "group-7"

    def all(self) -> list[Callable[[Row], bool]]:
        return [self.note, self.active, self.group]


def _as_written(rows: list[Row]) -> Filtered:
    conditions = Conditions()
    found = baseline.matching(rows, conditions.all())
    return Filtered([row["id"] for row in found], conditions.note_searches)


def _adaptive(rows: list[Row]) -> Filtered:
    conditions = Conditions()
    found = filter(PredicateChain(conditions.all()), rows)
    return Filtered([row["id"] for row in found], conditions.note_searches)


def _from_a_sample(rows: list[Row]) -> Filtered:
    conditions = Conditions()
    found = baseline.matching(rows, cheapest_first(conditions.all(), rows[:32]))
    return Filtered([row["id"] for row in found], conditions.note_searches)


SUITE = Suite(
    technique="indexing.predicate_order",
    variants=(
        Variant("as written", _as_written),
        Variant("adaptive chain", _adaptive),
        Variant("order from a sample", _from_a_sample),
    ),
    datasets={
        "small": partial(records, 500, note_words=30),
        "medium": partial(records, 3_000, note_words=30),
        "large": partial(records, 10_000, note_words=30),
    },
    equivalent=lambda expected, result: expected.rows == result.rows,
    observe=lambda found: {"note_searches": found.note_searches},
    notes="a pattern search in a text, a flag and an equality; the last rejects nearly all",
)
