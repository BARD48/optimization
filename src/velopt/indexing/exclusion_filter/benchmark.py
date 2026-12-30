"""A filter is made, sent as JSON, read on the other side and applied to a page of rows."""

from __future__ import annotations

import json
import random
from collections.abc import Callable, Iterable
from functools import partial
from typing import NamedTuple

from velopt.bench import Suite, Variant
from velopt.indexing.exclusion_filter import baseline, optimized
from velopt.indexing.exclusion_filter.optimized import MemberFilter

Make = Callable[[Iterable[int], Iterable[int]], MemberFilter]


class Data(NamedTuple):
    universe: frozenset[int]
    callers: list[frozenset[int]]
    rows: list[int | None]


class Result(NamedTuple):
    passed: list[list[int | None]]
    sent_bytes: int


def _data(count: int) -> Data:
    """Three callers who may see all but a few groups, and one who may see only a few."""
    pick = random.Random(count)
    universe = frozenset(range(100_000, 100_000 + count))
    numbers = sorted(universe)
    callers = [universe.difference(pick.sample(numbers, 10)) for _ in range(3)]
    callers.append(frozenset(pick.sample(numbers, 10)))
    rows: list[int | None] = [pick.choice(numbers) for _ in range(500)]
    rows[::25] = [None] * len(rows[::25])
    return Data(universe, callers, rows)


def _run(make: Make, data: Data) -> Result:
    passed, sent = [], 0
    for allowed in data.callers:
        message = json.dumps(make(allowed, data.universe).as_dict())
        sent += len(message)
        received = json.loads(message)
        keep = MemberFilter(
            received["kind"], frozenset(received["members"]), received["none_passes"]
        )
        passed.append([row for row in data.rows if keep(row)])
    return Result(passed, sent)


SUITE = Suite(
    technique="indexing.exclusion_filter",
    variants=(
        Variant("always include", partial(_run, baseline.include_filter)),
        Variant(
            "the shorter list",
            partial(_run, partial(optimized.choose_filter, new_members="either")),
        ),
    ),
    datasets={
        "small": partial(_data, 2_000),
        "medium": partial(_data, 20_000),
        "large": partial(_data, 100_000),
    },
    equivalent=lambda expected, result: expected.passed == result.passed,
    observe=lambda result: {"sent_bytes": result.sent_bytes},
    notes="four callers, 500 rows each",
)
