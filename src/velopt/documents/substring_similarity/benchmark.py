"""Pairs of page texts that are mostly equal, and pairs with nothing in common."""

from __future__ import annotations

import random
from collections.abc import Callable

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.documents.substring_similarity import baseline, optimized

Pairs = list[tuple[str, str]]


def edited(one: str, every: int, seed: int = 1) -> str:
    """``one`` with one sign in ``every`` replaced, as a second reading would differ."""
    draw = random.Random(seed)
    signs = list(one)
    for at in range(draw.randrange(every), len(signs), every):
        signs[at] = "#"
    return "".join(signs)


def _pairs(characters: int) -> Pairs:
    """Three long texts, each read again with many, some and a single difference."""
    pairs = []
    for seed, every in enumerate((100, 500, characters), start=1):
        one = text(characters // 4, seed)[:characters]
        pairs.append((one, edited(one, every, seed)))
    return pairs


def _nothing_in_common(characters: int) -> Pairs:
    """Where it does not pay: the matcher sees at once that no sign occurs in both."""
    return [("a" * characters, "b" * characters)]


def _with(similarity: Callable[[str, str], float]) -> Callable[[Pairs], list[float]]:
    return lambda pairs: [similarity(a, b) for a, b in pairs]


SUITE = Suite(
    technique="documents.substring_similarity",
    variants=(
        Variant("the matcher", _with(baseline.similarity)),
        Variant("substring search", _with(optimized.similarity)),
    ),
    datasets={
        "small": lambda: _pairs(300),
        "medium": lambda: _pairs(1500),
        "large": lambda: _pairs(3000),
        "unrelated": lambda: _nothing_in_common(20_000),
    },
    observe=lambda ratios: {"pairs": len(ratios)},
    notes="the gain grows with length and likeness; texts with no character in common"
    " (unrelated) are slower than with the matcher",
)
