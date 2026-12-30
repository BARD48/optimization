"""Documents of very different sizes for a next step that accepts 2,000 characters."""

from __future__ import annotations

import random
from collections.abc import Callable
from itertools import pairwise

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.serialization.split_units.baseline import slices, trust
from velopt.serialization.split_units.optimized import split_bounded

LIMIT = 2_000

Documents = list[str]
Parts = list[list[str]]


def _trust(documents: Documents) -> Parts:
    return [trust(document) for document in documents]


def _slices(documents: Documents) -> Parts:
    return [slices(document, LIMIT) for document in documents]


def _borders(documents: Documents) -> Parts:
    return [split_bounded(document, LIMIT) for document in documents]


def _documents(count: int, large: int) -> Callable[[], Documents]:
    def make() -> Documents:
        pick = random.Random(count)
        paragraphs = [text(pick.randint(5, 150), seed) for seed in range(100)]
        usual = ["\n\n".join(pick.choices(paragraphs, k=3)) for _ in range(count - 1)]
        return [*usual, "\n\n".join(pick.choices(paragraphs, k=large))]

    return make


def _observe(result: Parts) -> dict[str, float]:
    borders = [pair for parts in result for pair in pairwise(parts)]
    return {
        "longest_part": max(len(part) for parts in result for part in parts),
        "words_cut": sum(
            not (before[-1].isspace() or after[0].isspace()) for before, after in borders
        ),
    }


SUITE = Suite(
    technique="serialization.split_units",
    variants=(
        Variant("trust", _trust),
        Variant("fixed slices", _slices),
        Variant("structural borders", _borders),
    ),
    datasets={
        "small": _documents(20, 100),
        "medium": _documents(200, 2_000),
        "large": _documents(2_000, 20_000),
    },
    equivalent=lambda expected, result: (
        ["".join(parts) for parts in expected] == ["".join(parts) for parts in result]
    ),
    observe=_observe,
    time_is_secondary=True,
    notes=f"limit: {LIMIT} characters; equal means that the joined parts are the documents",
)
