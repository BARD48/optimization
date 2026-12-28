"""Decoding text by text with a look at each component, or all together with checks in bulk."""

from __future__ import annotations

import json

from velopt.bench import Suite, Variant
from velopt.bench.data import vectors
from velopt.vectors.batch_parse import baseline, optimized


def _texts(count: int, dims: int) -> list[str]:
    return [json.dumps(vector) for vector in vectors(count, dims)]


SUITE = Suite(
    technique="vectors.batch_parse",
    variants=(
        Variant("one by one", baseline.parse_vector_batch),
        Variant("all together", optimized.parse_vector_batch),
    ),
    datasets={
        "small": lambda: _texts(100, 32),
        "medium": lambda: _texts(2_000, 64),
        "large": lambda: _texts(1_000, 1024),
        "short": lambda: _texts(20_000, 3),
    },
    notes="converting the digits takes most of the time of long vectors, in both ways",
)
