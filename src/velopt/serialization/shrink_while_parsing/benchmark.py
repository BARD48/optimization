"""Recognition answers: one small value is wanted of each record, and a member repeats them all."""

from __future__ import annotations

import json
import random
from collections.abc import Callable
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.serialization.shrink_while_parsing import Kind, baseline, optimized

Case = tuple[bytes, list[Kind]]

_PICK = [
    Kind(lambda word: word["text"], keys={"text", "box", "confidence", "line"}),
    Kind(lambda page: page["words"], keys={"words", "full_text"}),
]
_KEEP_ALL = [Kind(lambda record: record, keys={"a"})]


def _answer(count: int) -> Case:
    draw = random.Random(count)
    texts = list(words(count))
    found = [
        {
            "text": word,
            "box": [draw.random() * 800 for _ in range(4)],
            "confidence": draw.random(),
            "line": number // 12,
        }
        for number, word in enumerate(texts)
    ]
    body = {"words": found, "full_text": " ".join(texts)}
    return json.dumps(body).encode(), _PICK


def _whole(count: int) -> Case:
    """Every record is needed as it is: the hook is paid for and saves nothing."""
    return json.dumps([{"a": number} for number in range(count)]).encode(), _KEEP_ALL


def _with(load: Callable[..., Any]) -> Callable[[Case], Any]:
    return lambda case: load(case[0], case[1])


SUITE = Suite(
    technique="serialization.shrink_while_parsing",
    variants=(
        Variant("decode, then shrink", _with(baseline.loads_shrunk)),
        Variant("shrink while parsing", _with(optimized.loads_shrunk)),
    ),
    datasets={
        "small": lambda: _answer(2_000),
        "medium": lambda: _answer(20_000),
        "large": lambda: _answer(80_000),
        "kept_whole": lambda: _whole(20_000),
    },
    time_is_secondary=True,
    notes="the figure to read is the Python peak; 'kept_whole' keeps every record",
)
