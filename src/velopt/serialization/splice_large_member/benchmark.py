"""An object with one long array of numbers: decode and then pack, or pack while decoding."""

from __future__ import annotations

import json
import random
import sys
from collections.abc import Callable, Mapping
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import records
from velopt.serialization.splice_large_member import baseline, optimized


def _document(count: int) -> bytes:
    pick = random.Random(count)
    samples = [pick.gauss(0, 1) for _ in range(count)]
    return json.dumps({"rows": records(20), "samples": samples, "count": count}).encode()


def _equal(expected: dict[str, Any], result: dict[str, Any]) -> bool:
    return expected.keys() == result.keys() and all(
        list(value) == list(result[name]) if name == "samples" else value == result[name]
        for name, value in expected.items()
    )


def _observe(document: dict[str, Any]) -> Mapping[str, float]:
    samples = document["samples"]
    objects = sum(map(sys.getsizeof, samples)) if isinstance(samples, list) else 0
    return {"bytes_of_samples": sys.getsizeof(samples) + objects}


def _with(read: Callable[[bytes, str], Any]) -> Callable[[bytes], Any]:
    return lambda data: read(data, "samples")


SUITE = Suite(
    technique="serialization.splice_large_member",
    variants=(
        Variant("json.loads", json.loads),
        Variant("json.loads, then array", _with(baseline.loads_spliced)),
        Variant("array in slices", _with(optimized.loads_spliced)),
    ),
    datasets={
        "small": lambda: _document(5_000),
        "medium": lambda: _document(100_000),
        "large": lambda: _document(1_000_000),
    },
    equivalent=_equal,
    observe=_observe,
    time_is_secondary=True,
    notes="compare the peak of memory; the digits are converted by the same code in all variants",
)
