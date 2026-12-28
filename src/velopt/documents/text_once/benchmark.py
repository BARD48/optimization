"""Four small checks over one document, with the text extracted per check or once."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.pdfs import make_pdf
from velopt.documents.text_once import baseline, optimized

_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")

#: What a pipeline typically asks. Each check goes through the pages on its own.
CHECKS: tuple[Callable[[Iterable[str]], Any], ...] = (
    lambda pages: [bool(text.strip()) for text in pages],
    lambda pages: sum(len(text.split()) for text in pages),
    lambda pages: [_DATE.findall(text) for text in pages],
    lambda pages: sum(ord(sign) > 127 for text in pages for sign in text),
)


@dataclass(frozen=True)
class Answers:
    answers: list[Any]
    extractions: int


def _with(kind: Callable[[bytes], Any]) -> Callable[[bytes], Answers]:
    def run(data: bytes) -> Answers:
        text = kind(data)
        try:
            return Answers([check(text) for check in CHECKS], text.extractions)
        finally:
            text.close()

    return run


SUITE = Suite(
    technique="documents.text_once",
    variants=(
        Variant("extract per check", _with(baseline.DocumentText)),
        Variant("extract once", _with(optimized.DocumentText)),
    ),
    datasets={
        "small": lambda: make_pdf(["text"] * 2),
        "medium": lambda: make_pdf(["text", "mixed"] * 5),
        "large": lambda: make_pdf(["text"] * 40),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda result: {"extractions": result.extractions},
    notes=f"{len(CHECKS)} checks over each document; opening it is part of the time",
)
