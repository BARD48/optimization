"""Build sorted postings from two columns and look up a share of the ids."""

from __future__ import annotations

import random
from array import array
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.memory._held import held_bytes
from velopt.memory.packed_pairs import baseline, optimized


@dataclass(frozen=True)
class Columns:
    keys: array[int]
    fields: array[int]
    lookups: list[int]


def _columns(count: int) -> Columns:
    pick = random.Random(count)
    keys = sorted(pick.randrange(1000, 1000 + count * 4) for _ in range(count))
    fields = array("Q", (pick.randrange(1, 500) for _ in range(count)))
    return Columns(array("Q", keys), fields, [pick.choice(keys) for _ in range(count // 5)])


def _use(build: Callable[[Any], Any]) -> Callable[[Columns], tuple[Any, list[list[int]]]]:
    def run(columns: Columns) -> tuple[Any, list[list[int]]]:
        postings = build(zip(columns.keys, columns.fields, strict=True))
        return postings, [postings.fields(key) for key in columns.lookups]

    return run


def _same(expected: Any, result: Any) -> bool:
    return expected[1] == result[1] and list(expected[0]) == list(result[0])


SUITE = Suite(
    technique="memory.packed_pairs",
    variants=(
        Variant("list of tuples", _use(baseline.TuplePostings)),
        Variant("packed", _use(optimized.PackedPostings)),
    ),
    datasets={
        "small": lambda: _columns(5000),
        "medium": lambda: _columns(30_000),
        "large": lambda: _columns(120_000),
    },
    equivalent=_same,
    observe=lambda result: {"held_bytes": held_bytes(result[0])},
    time_is_secondary=True,
    notes="held_bytes is the postings alone; time is building plus one lookup for five pairs",
)
