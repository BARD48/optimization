"""Searches that go on from what they found, in a collection where some subjects are small."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.concurrency.no_progress_stop import baseline, optimized
from velopt.concurrency.no_progress_stop.optimized import NextStep

ROUNDS = 12


@dataclass(frozen=True)
class Collection:
    notes: list[str]
    words_of: list[frozenset[str]]
    questions: list[str]


@dataclass(frozen=True)
class Outcome:
    found: list[frozenset[str]]
    rounds: int


def _collection(notes: int) -> Collection:
    """Subjects of different size. Each note shares one word with the note before it."""
    pick, questions, number = random.Random(notes), [], 0
    texts: list[str] = []
    filler = words(500, notes)
    while len(texts) < notes:
        questions.append(f"link{number}")
        for _ in range(pick.choice((1, 2, 3, 5, 9))):
            texts.append(f"link{number} {' '.join(pick.choices(filler, k=8))} link{number + 1}")
            number += 1
        number += 1
    pick.shuffle(texts)
    return Collection(texts, [frozenset(text.split()) for text in texts], questions[:12])


def _search(
    make: Callable[[], baseline.FixedRounds | optimized.NoveltyGate[str]],
) -> Callable[[Collection], Outcome]:
    def run(collection: Collection) -> Outcome:
        found, rounds = [], 0
        for question in collection.questions:
            gate, terms, hits = make(), {question}, set()
            step = NextStep.GO_ON
            while step is not NextStep.STOP:
                results = [
                    note
                    for note, held in zip(collection.notes, collection.words_of, strict=True)
                    if not terms.isdisjoint(held)
                ]
                hits.update(results)
                terms |= {word for note in results for word in note.split() if "link" in word}
                step = gate.round(results).step
            found.append(frozenset(hits))
            rounds += gate.rounds
        return Outcome(found, rounds)

    return run


SUITE = Suite(
    technique="concurrency.no_progress_stop",
    variants=(
        Variant(f"{ROUNDS} rounds", _search(lambda: baseline.FixedRounds(ROUNDS))),
        Variant(
            "until nothing is new",
            _search(lambda: optimized.NoveltyGate(patience=1, most_rounds=ROUNDS)),
        ),
    ),
    datasets={
        "small": lambda: _collection(200),
        "medium": lambda: _collection(1500),
        "large": lambda: _collection(6000),
    },
    equivalent=lambda expected, result: expected.found == result.found,
    observe=lambda outcome: {"rounds": outcome.rounds},
    notes="twelve searches; in this collection an empty round means that nothing can follow",
)
