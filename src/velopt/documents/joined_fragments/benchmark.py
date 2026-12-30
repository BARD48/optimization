"""Pages whose layer is torn by a seeded damage, read a second time with misread characters.

The answers differ on purpose. What has to be equal is every character that is not a space; what
counts is how many torn places were closed and how many real word borders were lost.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.documents.joined_fragments.baseline import close_spaced_letters
from velopt.documents.joined_fragments.optimized import join_fragments, reading_vocabulary


@dataclass(frozen=True)
class Page:
    truth: str
    layer: str
    reading: str


@dataclass(frozen=True)
class Outcome:
    pages: list[Page]
    texts: list[str]


def tear(truth: str, share: float, seed: int) -> str:
    """Spread the letters of a share of the words: pieces of one to three letters."""
    draw = random.Random(seed)
    words = []
    for word in truth.split(" "):
        if len(word) >= 4 and draw.random() < share:
            pieces, at = [], 0
            while at < len(word):
                size = draw.randint(1, 3)
                pieces.append(word[at : at + size])
                at += size
            word = " ".join(pieces)
        words.append(word)
    return " ".join(words)


def misread(truth: str, share: float, seed: int) -> str:
    """Change one letter in a share of the words."""
    draw = random.Random(seed)
    words = []
    for word in truth.split(" "):
        if draw.random() < share:
            at = draw.randrange(len(word))
            word = word[:at] + draw.choice("abcdeilmnort") + word[at + 1 :]
        words.append(word)
    return " ".join(words)


def borders(value: str) -> set[int]:
    """The spaces of a text, as positions among its other characters."""
    found, position = set(), 0
    for sign in value:
        if sign == " ":
            found.add(position)
        else:
            position += 1
    return found


def _pages(count: int, torn: float = 0.15) -> list[Page]:
    pages = []
    for number in range(count):
        truth = text(300, seed=number % 20)
        pages.append(Page(truth, tear(truth, torn, number), misread(truth, 0.05, number + 7)))
    return pages


def _with(repair: Callable[[Page], str]) -> Callable[[list[Page]], Outcome]:
    return lambda pages: Outcome(pages, [repair(page) for page in pages])


def _observe(outcome: Outcome) -> dict[str, float]:
    left = lost = 0
    for page, result in zip(outcome.pages, outcome.texts, strict=True):
        truth, before, after = borders(page.truth), borders(page.layer), borders(result)
        left += len(after - truth)
        lost += len((before - after) & truth)
    return {"torn_places_left": left, "word_borders_lost": lost}


SUITE = Suite(
    technique="documents.joined_fragments",
    variants=(
        Variant("layer as it is", _with(lambda page: page.layer)),
        Variant("single letters", _with(lambda page: close_spaced_letters(page.layer))),
        Variant(
            "with a witness",
            _with(lambda page: join_fragments(page.layer, reading_vocabulary(page.reading)).text),
        ),
    ),
    datasets={
        "small": lambda: _pages(5),
        "medium": lambda: _pages(40),
        "large": lambda: _pages(200),
        "undamaged": lambda: _pages(40, torn=0.0),
    },
    equivalent=lambda a, b: (
        [t.replace(" ", "") for t in a.texts] == [t.replace(" ", "") for t in b.texts]
    ),
    observe=_observe,
    time_is_secondary=True,
    notes="made-up words, many of them as short as the pieces; 5 of 100 words are misread",
)
