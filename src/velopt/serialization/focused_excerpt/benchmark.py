"""Long texts in which the wanted words stand anywhere, shown in three hundred characters."""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import NamedTuple

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.serialization.focused_excerpt.baseline import head
from velopt.serialization.focused_excerpt.optimized import FocusedExcerpt, excerpt

BUDGET = 300


class Case(NamedTuple):
    text: str
    words: tuple[str, ...]


class Shown(NamedTuple):
    cases: list[Case]
    excerpts: list[FocusedExcerpt]


def make(count: int, length: int) -> list[Case]:
    """Two names of each question stand together somewhere, a third one somewhere else."""
    pick = random.Random(count)
    cases = []
    for number in range(count):
        parts = text(length, seed=number + 1).split(" ")
        names = (f"Quartz{number}", f"Éclair{number}", f"Viaduct{number}")
        at = pick.randrange(len(parts))
        parts[at:at] = [names[0], "and", names[1]]
        parts.insert(pick.randrange(len(parts)), names[2])
        cases.append(Case(" ".join(parts), tuple(name.lower() for name in names)))
    return cases


def _with(show: Callable[..., FocusedExcerpt]) -> Callable[[list[Case]], Shown]:
    return lambda cases: Shown(cases, [show(one.text, one.words, BUDGET) for one in cases])


def honest(shown: Shown) -> bool:
    """Everything shown stands in the text at the place that is named, and the budget is kept."""
    return all(
        len(one.text) <= BUDGET
        and all(case.text[start:end] in one.text for start, end in one.spans)
        and list(one.spans) == sorted(one.spans)
        for case, one in zip(shown.cases, shown.excerpts, strict=True)
    )


def _seen(shown: Shown) -> float:
    found = [
        word in one.text.lower()
        for case, one in zip(shown.cases, shown.excerpts, strict=True)
        for word in case.words
    ]
    return sum(found) / len(found)


SUITE = Suite(
    technique="serialization.focused_excerpt",
    variants=(
        Variant("the beginning", _with(head)),
        Variant("around the words", _with(excerpt)),
    ),
    datasets={
        "small": lambda: make(10, 1_000),
        "medium": lambda: make(40, 4_000),
        "large": lambda: make(60, 10_000),
    },
    equivalent=lambda expected, result: honest(expected) and honest(result),
    observe=lambda shown: {
        "wanted_words_seen": round(_seen(shown), 3),
        "characters": sum(len(one.text) for one in shown.excerpts),
    },
    time_is_secondary=True,
    notes="both show true parts of the text within the same limit; look at the words seen",
)
