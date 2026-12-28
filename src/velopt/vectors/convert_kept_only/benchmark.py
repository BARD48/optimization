"""Reading a prefix of long vectors: convert everything, or only what is kept."""

from __future__ import annotations

import json
from collections.abc import Callable

from velopt.bench import Suite, Variant
from velopt.bench.data import vectors
from velopt.vectors.convert_kept_only import baseline, optimized

#: Texts of vectors, and how many components to keep.
Case = tuple[list[str], int]


def _case(count: int, size: int, kept: int) -> Case:
    return [json.dumps(vector) for vector in vectors(count, size)], kept


def _parse(parse: Callable[[str, int], list[float]]) -> Callable[[Case], list[list[float]]]:
    return lambda case: [parse(text, case[1]) for text in case[0]]


SUITE = Suite(
    technique="vectors.convert_kept_only",
    variants=(
        Variant("convert all, cut", _parse(baseline.parse_prefix)),
        Variant("convert the kept", _parse(optimized.parse_prefix)),
    ),
    datasets={
        "small": lambda: _case(4, 1024, 256),
        "medium": lambda: _case(50, 1536, 256),
        "large": lambda: _case(200, 3072, 512),
        "all kept": lambda: _case(50, 1536, 1536),
    },
    notes="in 'all kept' nothing is cut off, so there is nothing to save",
)
