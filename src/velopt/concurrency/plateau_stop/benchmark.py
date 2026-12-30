"""A repair that fixes well at first and later breaks more than it mends."""

from __future__ import annotations

import random
from collections.abc import Callable

from velopt.bench import Suite, Variant
from velopt.concurrency.plateau_stop import baseline, optimized
from velopt.concurrency.plateau_stop.optimized import Repaired

ROUNDS = 40
#: the failing items of a document, and the seed of its repairs
Document = tuple[tuple[bool, ...], int]


def _failures(document: list[bool]) -> int:
    return sum(document)


def _repairer(seed: int) -> Callable[[list[bool]], list[bool]]:
    pick = random.Random(seed)
    round_ = 0

    def repair(document: list[bool]) -> list[bool]:
        nonlocal round_
        round_ += 1
        # A broken item is mended often. A sound one is broken more often with every round,
        # as when later repairs work on ever more patched material.
        harm = 0.01 * round_
        for place, broken in enumerate(document):
            if broken:
                document[place] = pick.random() >= 0.4
            elif pick.random() < harm:
                document[place] = True
        return document

    return repair


def _document(size: int) -> Document:
    pick = random.Random(size)
    return tuple(pick.random() < 0.6 for _ in range(size)), size


def _fixed(data: Document) -> Repaired[list[bool]]:
    return baseline.fixed_rounds(list(data[0]), _repairer(data[1]), _failures, rounds=ROUNDS)


def _stopping(data: Document) -> Repaired[list[bool]]:
    stop: optimized.PlateauStop[list[bool]] = optimized.PlateauStop(patience=4, max_rounds=ROUNDS)
    return stop.run(list(data[0]), _repairer(data[1]), _failures)


SUITE = Suite(
    technique="concurrency.plateau_stop",
    variants=(Variant(f"{ROUNDS} rounds", _fixed), Variant("stop on a plateau", _stopping)),
    datasets={
        "small": lambda: _document(200),
        "medium": lambda: _document(2000),
        "large": lambda: _document(20000),
    },
    equivalent=lambda expected, result: result.failures <= expected.failures,
    observe=lambda result: {"rounds": result.rounds, "failures_left": result.failures},
    notes="a made-up repair that gets worse; one that improves late would favour fixed rounds",
)
