"""Texts that arrive word by word, one of them with a forbidden number near its end."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.io.hold_back.baseline import CheckAtEnd
from velopt.io.hold_back.optimized import ForbiddenText, HoldBack

#: A made-up card number: four groups of four digits, not part of a longer number.
CARD = re.compile(r"(?<!\d)\d{4}(?:[ -]\d{4}){3}(?!\d)")
CARD_LENGTH = 21


@dataclass(frozen=True)
class Outcome:
    #: For each text what was released, and the place of the forbidden part or -1.
    texts: list[tuple[str, int]]
    #: The largest number of characters that had arrived but not been released.
    most_held: int


def _stream(count: int) -> list[str]:
    return [f"{word} " for word in words(count)]


def _texts(count: int) -> list[list[str]]:
    clean = _stream(count)
    late = len(clean) * 9 // 10
    return [clean, [*clean[:late], "1234 ", "5678 90", "12 3456", " ", *clean[late:]]]


def _with(make: Callable[[], CheckAtEnd | HoldBack]) -> Callable[[list[list[str]]], Outcome]:
    def run(texts: list[list[str]]) -> Outcome:
        results, most = [], 0
        for chunks in texts:
            check, released, position = make(), [], -1
            try:
                for chunk in chunks:
                    released.append(check.feed(chunk))
                    most = max(most, check.held)
                released.append(check.finish())
            except ForbiddenText as error:
                released.append(error.clean)
                position = error.position
            results.append(("".join(released), position))
        return Outcome(results, most)

    return run


SUITE = Suite(
    technique="io.hold_back",
    variants=(
        Variant("check at the end", _with(lambda: CheckAtEnd(CARD))),
        Variant("hold back the end", _with(lambda: HoldBack(CARD, CARD_LENGTH))),
    ),
    datasets={
        "small": lambda: _texts(1_000),
        "medium": lambda: _texts(10_000),
        "large": lambda: _texts(100_000),
    },
    equivalent=lambda expected, result: expected.texts == result.texts,
    observe=lambda result: {"most_characters_held": result.most_held},
    time_is_secondary=True,
    notes="the characters held are what a reader waits for",
)
