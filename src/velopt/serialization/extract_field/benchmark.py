"""Decoding everything against decoding one member, on number-heavy and on text-heavy documents."""

from __future__ import annotations

import json
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import records, vector_answer
from velopt.serialization.extract_field import baseline, optimized


def _text_heavy() -> bytes:
    return json.dumps({"rows": records(2000), "usage": {"units": 7}}).encode()


def _whole(data: bytes) -> Any:
    return baseline.extract_field(data, "usage")


def _member(data: bytes) -> Any:
    return optimized.extract_field(data, "usage")


SUITE = Suite(
    technique="serialization.extract_field",
    variants=(Variant("decode everything", _whole), Variant("decode one member", _member)),
    datasets={
        "small": lambda: vector_answer(16, 256),
        "medium": lambda: vector_answer(64, 1024),
        "large": lambda: vector_answer(256, 1536),
        "text": _text_heavy,
    },
    notes="'text' holds few numbers, so there is little to save",
)
