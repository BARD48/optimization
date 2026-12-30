"""A library imported again: new identifiers, some items cut in two, some rewritten.

The answers come from a stand-in system that finds nine of ten expected items. Old identifiers
score nothing; labels that are found again show what the system does.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.data import words as made_words
from velopt.measurement.reanchored_labels.baseline import count_hits
from velopt.measurement.reanchored_labels.optimized import (
    Label,
    content_digest,
    reanchor,
    score_answers,
)


@dataclass(frozen=True)
class Data:
    labels: list[Label]
    items: dict[str, str]
    answers: dict[str, list[str]]


@dataclass(frozen=True)
class Outcome:
    labels: int
    hits: int
    unresolved: int


def make(count: int, *, same_ids: bool = False, seed: int = 1) -> Data:
    """``count`` items, every fourth one labelled. With ``same_ids`` nothing changed at all."""
    draw = random.Random(seed)
    pool = made_words(60 * count, seed)
    others = made_words(60 * count, seed + 1)
    items: dict[str, str] = {}
    labels, answers = [], {}
    for number in range(count):
        words = pool[60 * number : 60 * (number + 1)]
        content = " ".join(words)
        kind = "kept" if same_ids else draw.choice(("kept", "kept", "cut", "edited", "gone"))
        new = str(number) if same_ids else f"n{number}"
        if kind == "kept":
            parts = {new: content}
        elif kind == "cut":
            parts = {f"{new}a": " ".join(words[:31]), f"{new}b": " ".join(words[31:])}
        elif kind == "edited":
            parts = {new: f"Revised. {content} See also the notes."}
        else:
            parts = {new: " ".join(others[60 * number : 60 * (number + 1)])}
        items.update(parts)
        if number % 4 == 0:
            case = f"case {number}"
            labels.append(Label(case, str(number), content, content_digest(content)))
            answers[case] = [draw.choice(list(parts))] if draw.random() < 0.9 else []
    return Data(labels, items, answers)


def by_old_identifiers(data: Data) -> Outcome:
    expected = [(label.case, label.old_id) for label in data.labels]
    return Outcome(len(data.labels), count_hits(expected, data.answers), 0)


def found_again(data: Data) -> Outcome:
    score = score_answers(reanchor(data.labels, data.items), data.answers)
    return Outcome(score.total, len(score.hit), len(score.unresolved))


SUITE = Suite(
    technique="measurement.reanchored_labels",
    variants=(
        Variant("old identifiers", by_old_identifiers),
        Variant("found again", found_again),
    ),
    datasets={
        "small": lambda: make(200),
        "medium": lambda: make(2_000),
        "large": lambda: make(10_000),
        "nothing_changed": lambda: make(2_000, same_ids=True),
    },
    equivalent=lambda a, b: a.labels == b.labels,
    observe=lambda result: {"hits": result.hits, "unresolved": result.unresolved},
    time_is_secondary=True,
    notes="nine of ten expected items are answered; gone items should be unresolved",
)
