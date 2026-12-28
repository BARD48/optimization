"""A text is opened and edited forty times: mostly typing in one place, sometimes a jump."""

from __future__ import annotations

import random
import re
from functools import partial
from typing import NamedTuple

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.indexing.local_retokenize import baseline
from velopt.indexing.local_retokenize.optimized import TokenizedText

PATTERN = re.compile(r"\w+|[^\w\s]")
Edit = tuple[int, int, str]


class Data(NamedTuple):
    text: str
    edits: list[Edit]


class Result(NamedTuple):
    counts: list[int]
    spans: list[tuple[int, int]]


def _data(count: int, edits: int = 40) -> Data:
    pick = random.Random(count)
    content = text(count, seed=count)
    length, place, chosen = len(content), 0, []
    for number in range(edits):
        if number % 10 == 0:
            place = pick.randrange(length - 50)
        if pick.random() < 0.2:
            chosen.append((place, place + 3, ""))
            length -= 3
        else:
            chosen.append((place, place, pick.choice(["a", "e", " ", ". ", "new word "])))
            length += len(chosen[-1][2])
            place += len(chosen[-1][2])
    return Data(content, chosen)


def _apply(document: baseline.Retokenized | TokenizedText, edits: list[Edit]) -> Result:
    counts = []
    for edit in edits:
        document.edit(*edit)
        counts.append(len(document))
    return Result(counts, document.spans())


SUITE = Suite(
    technique="indexing.local_retokenize",
    variants=(
        Variant(
            "everything again",
            lambda data: _apply(baseline.Retokenized(data.text, PATTERN), data.edits),
        ),
        Variant(
            "around the edit", lambda data: _apply(TokenizedText(data.text, PATTERN), data.edits)
        ),
    ),
    datasets={
        "small": partial(_data, 500),
        "medium": partial(_data, 3_000),
        "large": partial(_data, 10_000),
    },
    observe=lambda result: {"tokens": len(result.spans)},
    notes="a run opens the text, makes 40 edits, counts the tokens after each and lists them once",
)
