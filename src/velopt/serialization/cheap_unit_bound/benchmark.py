"""Items checked against a token limit; most are far from it."""

from __future__ import annotations

import re
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.serialization.cheap_unit_bound import CheapBound
from velopt.serialization.cheap_unit_bound.baseline import ExactLimit

LIMIT = 200
_PIECE = re.compile(r"\w{1,4}|[^\w\s]")


@dataclass(frozen=True)
class Outcome:
    fits: list[bool]
    exact_counts: int


def count_tokens(text: str) -> int:
    """A stand-in for a tokenizer: work in proportion to the text."""
    return sum(1 for _ in _PIECE.finditer(text))


def _items(number: int) -> list[str]:
    # Mostly short items, some around the limit, a few far beyond it.
    lengths = (10, 20, 30, 15, 40, 100, 25, 130, 12, 900)
    return [" ".join(words(lengths[n % len(lengths)], seed=n)) for n in range(number)]


def _samples() -> list[str]:
    return [" ".join(words(60, seed=10_000 + n)) for n in range(20)]


def _exact(items: list[str]) -> Outcome:
    limit = ExactLimit(LIMIT, count_tokens)
    return Outcome([limit.check(text, "words").fits for text in items], len(items))


def _bounded(prepared: tuple[CheapBound, list[str]]) -> Outcome:
    bound, items = prepared
    verdicts = [bound.check(text, "words") for text in items]
    return Outcome([v.fits for v in verdicts], sum(v.counted is not None for v in verdicts))


def _calibrate(items: list[str]) -> tuple[CheapBound, list[str]]:
    bound = CheapBound(LIMIT, count_tokens)
    bound.calibrate("words", _samples())
    return bound, items


SUITE = Suite(
    technique="serialization.cheap_unit_bound",
    variants=(Variant("count all", _exact), Variant("bound in bytes", _bounded, setup=_calibrate)),
    datasets={
        "small": lambda: _items(100),
        "medium": lambda: _items(1_000),
        "large": lambda: _items(8_000),
    },
    equivalent=lambda expected, result: expected.fits == result.fits,
    observe=lambda o: {"exact_counts": o.exact_counts},
    notes="calibration is done once and is not timed",
)
