"""Group rows by a key that is unique for most of them, then look keys up."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.memory._held import held_bytes
from velopt.memory.single_or_many import baseline, optimized


@dataclass(frozen=True)
class Rows:
    pairs: list[tuple[str, int]]
    lookups: list[str]


def _rows(count: int) -> Rows:
    """Nine keys in ten have one value, the others two to nine."""
    pick = random.Random(count)
    pairs = [
        (f"key-{key}", pick.randrange(10**6))
        for key in range(count)
        for _ in range(1 if pick.random() < 0.9 else pick.randint(2, 9))
    ]
    pick.shuffle(pairs)
    return Rows(pairs, [f"key-{pick.randrange(count + count // 10)}" for _ in range(count // 2)])


def _use(build: Callable[[Any], Any]) -> Callable[[Rows], tuple[Any, list[tuple[int, ...]]]]:
    def run(rows: Rows) -> tuple[Any, list[tuple[int, ...]]]:
        held = build(rows.pairs)
        return held, [held.get(key) for key in rows.lookups]

    return run


def _same(expected: Any, result: Any) -> bool:
    return expected[1] == result[1] and list(expected[0].items()) == list(result[0].items())


SUITE = Suite(
    technique="memory.single_or_many",
    variants=(
        Variant("dict of lists", _use(baseline.DictOfLists)),
        Variant("one or many", _use(optimized.OneOrMany)),
    ),
    datasets={
        "small": lambda: _rows(3000),
        "medium": lambda: _rows(30_000),
        "large": lambda: _rows(120_000),
    },
    equivalent=_same,
    observe=lambda result: {"held_bytes": held_bytes(result[0])},
    time_is_secondary=True,
    notes="held_bytes includes the keys and the values themselves, which both variants share",
)
