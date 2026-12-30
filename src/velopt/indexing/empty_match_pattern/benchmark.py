"""Remarks such as [12](see page 3) removed from a text."""

from __future__ import annotations

import random
import re
from functools import partial

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.indexing.empty_match_pattern import baseline, optimized

PARTS = (r"\[\d+\]", r"\(see [^)]*\)", r"\{[a-z]+\}", r"<[^>]*>")
MARKS = ("[12]", "(see page 3)", "{note}", "<b>")


def _text(count: int) -> str:
    """Words, one in twenty followed by one to four of the marks, in the right order."""
    pick = random.Random(count)
    pieces = []
    for word in words(count, seed=count):
        pieces.append(word)
        if pick.random() < 0.05:
            pieces.append("".join(mark for mark in MARKS if pick.random() < 0.5))
    return " ".join(pieces)


def _remove(pattern: re.Pattern[str], text: str) -> tuple[str, int]:
    return pattern.subn("", text)


SUITE = Suite(
    technique="indexing.empty_match_pattern",
    variants=(
        Variant("every part optional", partial(_remove, baseline.optional_parts_pattern(PARTS))),
        Variant("at least one part", partial(_remove, optimized.safe_remove_pattern(PARTS))),
    ),
    datasets={
        "small": partial(_text, 1_000),
        "medium": partial(_text, 10_000),
        "large": partial(_text, 50_000),
    },
    equivalent=lambda expected, result: expected[0] == result[0],
    observe=lambda result: {"substitutions": result[1], "characters_left": len(result[0])},
)
