"""Decoding with and without the conversion of numbers."""

from __future__ import annotations

import json
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import records, vector_answer
from velopt.serialization.skip_numbers import baseline, optimized


def without_numbers(value: Any) -> Any:
    """A copy with ``None`` for each number, so that both results can be compared."""
    if isinstance(value, dict):
        return {name: without_numbers(member) for name, member in value.items()}
    if isinstance(value, list):
        return [without_numbers(member) for member in value]
    return None if isinstance(value, int | float) and not isinstance(value, bool) else value


def _same_structure(expected: Any, result: Any) -> bool:
    return bool(without_numbers(expected) == result)


SUITE = Suite(
    technique="serialization.skip_numbers",
    variants=(
        Variant("json.loads", baseline.loads_without_numbers),
        Variant("numbers left out", optimized.loads_without_numbers),
    ),
    datasets={
        "small": lambda: vector_answer(16, 256),
        "medium": lambda: vector_answer(64, 1024),
        "large": lambda: vector_answer(256, 1536),
        "text": lambda: json.dumps(records(2000)).encode(),
    },
    equivalent=_same_structure,
    notes="'text' holds few numbers, so there is little to save",
)
