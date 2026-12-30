"""Decode rows with two repeating columns and one unique column, and hold them."""

from __future__ import annotations

import random
from collections.abc import Callable

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.memory._held import held_bytes
from velopt.memory.shared_strings import baseline, optimized

Row = tuple[str, str, str]


def _rows(count: int) -> list[tuple[bytes, bytes, bytes]]:
    pick = random.Random(count)
    cities = [f"{a} {b}".encode() for a, b in zip(words(200, 2), words(200, 3), strict=True)]
    states = [b"waiting for approval", b"approved", b"rejected by a reviewer"]
    return [(f"{n:012x}".encode(), pick.choice(cities), pick.choice(states)) for n in range(count)]


def _decode(
    make: Callable[[], baseline.NoPool | optimized.StringPool],
) -> Callable[[list[tuple[bytes, bytes, bytes]]], list[Row]]:
    def run(rows: list[tuple[bytes, bytes, bytes]]) -> list[Row]:
        share = make().share
        return [
            (key.decode(), share(city.decode()), share(state.decode())) for key, city, state in rows
        ]

    return run


SUITE = Suite(
    technique="memory.shared_strings",
    variants=(
        Variant("separate strings", _decode(baseline.NoPool)),
        Variant("pool", _decode(optimized.StringPool)),
    ),
    datasets={
        "small": lambda: _rows(5000),
        "medium": lambda: _rows(50_000),
        "large": lambda: _rows(250_000),
    },
    observe=lambda rows: {"held_bytes": held_bytes(rows)},
    time_is_secondary=True,
    notes="held_bytes is the rows with all their strings, each object counted once",
)
