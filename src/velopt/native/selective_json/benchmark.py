"""One member of a large document: read with the whole, with Python hooks, with a native scan."""

from __future__ import annotations

import json
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import records, vector_answer
from velopt.native.selective_json import baseline, optimized


def _whole(data: bytes) -> Any:
    return baseline.extract_field(data, "usage")


def _python_hooks(data: bytes) -> Any:
    from velopt.serialization.extract_field.optimized import extract_field

    return extract_field(data, "usage")


def _native_scan(data: bytes) -> Any:
    return optimized.extract_field(data, "usage")


def _no_extension() -> str | None:
    if optimized.native_available():
        return None
    return "the compiled extension velopt._native is not installed"


def _text_heavy() -> bytes:
    return json.dumps({"rows": records(2000), "usage": {"units": 7}}).encode()


SUITE = Suite(
    technique="native.selective_json",
    variants=(
        Variant("json.loads", _whole),
        Variant("python, numbers skipped", _python_hooks),
        Variant("native scan", _native_scan, unavailable=_no_extension),
    ),
    datasets={
        "small": lambda: vector_answer(16, 256),
        "medium": lambda: vector_answer(64, 1024),
        "large": lambda: vector_answer(256, 1536),
        "text": _text_heavy,
    },
    notes="'text' holds few numbers and many short strings",
)
