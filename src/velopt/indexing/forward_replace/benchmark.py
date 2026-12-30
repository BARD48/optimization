"""Unescaped quotes inside a quoted text: start over after each repair, or go on behind it."""

from __future__ import annotations

import random
from functools import partial

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.indexing.forward_replace import baseline, optimized
from velopt.indexing.forward_replace.optimized import Repair


def bare_quote(text: str, position: int) -> Repair | None:
    """The next quote without a backslash before it."""
    at = text.find('"', position)
    while at != -1:
        slashes = at
        while slashes and text[slashes - 1] == "\\":
            slashes -= 1
        if (at - slashes) % 2 == 0:
            return Repair(at, at + 1, '\\"')
        at = text.find('"', at + 1)
    return None


def _text(count: int) -> str:
    """Words, one in ten in quotes; some of the quotes are already escaped."""
    pick = random.Random(count)
    return " ".join(
        f'"{word}"' if chance < 0.08 else f'\\"{word}\\"' if chance < 0.1 else word
        for word, chance in ((word, pick.random()) for word in words(count, seed=count))
    )


SUITE = Suite(
    technique="indexing.forward_replace",
    variants=(
        Variant("start over", lambda text: baseline.replace_with_restart(text, bare_quote)),
        Variant("go on behind", lambda text: optimized.replace_forward(text, bare_quote)),
    ),
    datasets={
        "small": partial(_text, 700),
        "medium": partial(_text, 1_500),
        "large": partial(_text, 3_000),
    },
    observe=lambda result: {"repairs": result[1]},
)
