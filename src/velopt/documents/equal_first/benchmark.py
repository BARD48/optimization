"""Pairs of page texts, most of them equal, as when a document is read a second time."""

from __future__ import annotations

import random
from collections.abc import Callable

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.documents.equal_first import baseline, optimized

Pairs = list[tuple[str, str]]


def _pairs(count: int, characters: int, seed: int = 1) -> Pairs:
    """Of ten pairs, eight are equal, one has a few changed signs and one is another text."""
    draw = random.Random(seed)
    pairs = []
    for number in range(count):
        one = text(characters // 4, seed + number)[:characters]
        other = "".join(list(one))  # equal, but another object, as if read again
        if number % 10 == 8:
            signs = list(one)
            for _ in range(5):
                signs[draw.randrange(len(signs))] = "#"
            other = "".join(signs)
        elif number % 10 == 9:
            other = text(characters // 4, seed + 1000 + number)[:characters]
        pairs.append((one, other))
    return pairs


def _with(similarity: Callable[[str, str], float]) -> Callable[[Pairs], list[float]]:
    return lambda pairs: [similarity(a, b) for a, b in pairs]


SUITE = Suite(
    technique="documents.equal_first",
    variants=(
        Variant("always the matcher", _with(baseline.text_similarity)),
        Variant("equality first", _with(optimized.text_similarity)),
    ),
    datasets={
        "small": lambda: _pairs(10, 200),
        "medium": lambda: _pairs(10, 600),
        "large": lambda: _pairs(10, 1300),
    },
    observe=lambda ratios: {"pairs": len(ratios), "equal": ratios.count(1.0)},
    notes="eight pairs of ten are equal; pairs that differ cost the same in both",
)
