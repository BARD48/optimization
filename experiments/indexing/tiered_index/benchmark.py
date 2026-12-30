"""One huge partition, a few middle ones and very many tiny ones, changed and asked in turn."""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import Any, NamedTuple

from experiments.indexing.tiered_index import baseline, optimized
from velopt.bench import Suite, Variant

Operation = tuple[str, int, int, int]


class Outcome(NamedTuple):
    answers: list[Any]
    moves: int


def make(entries: int) -> list[Operation]:
    """Partition 0 gets most of the entries, 1 to 5 a fifth, and the rest goes to tiny ones."""
    pick = random.Random(entries)

    def partition() -> int:
        share = pick.random()
        if share < 0.6:
            return 0
        return pick.randint(1, 5) if share < 0.8 else pick.randint(6, 6 + entries // 20)

    operations: list[Operation] = []
    added: list[Operation] = []
    for number in range(entries):
        added.append(("add", partition(), pick.randrange(1_000_000), number))
        operations.append(added[-1])
        if number % 4 == 0:
            low = pick.randrange(1_000_000)
            operations.append(("between", partition(), low, low + 500))
        if number % 8 == 0:
            operations.append(("remove", *pick.choice(added)[1:]))
    return operations


def _with(create: Callable[[], Any]) -> Callable[[list[Operation]], Outcome]:
    def run(operations: list[Operation]) -> Outcome:
        index = create()
        answers = [
            getattr(index, name)(partition, first, second)
            for name, partition, first, second in operations
        ]
        return Outcome(answers, getattr(index, "moves", 0))

    return run


SUITE = Suite(
    technique="indexing.tiered_index",
    variants=(
        Variant("one sorted list each", _with(baseline.SortedIndex)),
        Variant("tiers", _with(optimized.TieredIndex)),
    ),
    datasets={
        "small": lambda: make(3_000),
        "medium": lambda: make(25_000),
        "large": lambda: make(80_000),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {"moves": outcome.moves},
    notes="the answer of every single operation is compared",
)
