"""Hand-picked examples against generated inputs, on functions with planted mistakes."""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.differential_test import baseline, optimized

Function = Callable[[list[int]], list[int]]


def reference(numbers: list[int]) -> list[int]:
    return sorted(numbers)


def _correct(numbers: list[int]) -> list[int]:
    return sorted(numbers, reverse=True)[::-1]


#: Each is right for the usual input.
MISTAKES: dict[str, Function] = {
    "drops repeated numbers": lambda n: sorted(set(n)),
    "fails on empty input": lambda n: [min(n), *sorted(n)[1:]],
    "sorts blocks of 16 only": lambda n: [
        x for i in range(0, len(n), 16) for x in sorted(n[i:][:16])
    ],
    "ignores the sign of large numbers": lambda n: sorted(
        n, key=lambda x: abs(x) if x < -90 else x
    ),
    "loses the last of 25 or more": lambda n: sorted(n)[: len(n) - (len(n) > 24)],
}


@dataclass(frozen=True)
class Found:
    accepts_the_right_one: bool
    mistakes: int


def numbers(pick: random.Random) -> tuple[list[int]]:
    return ([pick.randint(-100, 100) for _ in range(pick.randrange(40))],)


def _by_hand(runs: int) -> Found:
    examples = [([3, 1, 2],), ([1],), ([5, 4, 3, 2, 1],), ([-1, 7, 0],)]
    return Found(
        baseline.same_on_examples(reference, _correct, examples),
        sum(
            not baseline.same_on_examples(reference, mistaken, examples)
            for mistaken in MISTAKES.values()
        ),
    )


def _generated(runs: int) -> Found:
    return Found(
        optimized.compare_functions(reference, _correct, numbers, runs=runs) is None,
        sum(
            optimized.compare_functions(
                reference, mistaken, numbers, hard=[([],)], runs=runs, max_shrinks=100
            )
            is not None
            for mistaken in MISTAKES.values()
        ),
    )


def _facts(found: Found) -> Mapping[str, float]:
    return {"mistakes_found": found.mistakes, "of": len(MISTAKES)}


SUITE = Suite(
    technique="measurement.differential_test",
    variants=(Variant("examples by hand", _by_hand), Variant("generated inputs", _generated)),
    datasets={"small": lambda: 150, "medium": lambda: 1_500, "large": lambda: 10_000},
    equivalent=lambda a, b: a.accepts_the_right_one and b.accepts_the_right_one,
    observe=_facts,
    time_is_secondary=True,
    notes="mistakes_found: wrong versions of a sort that were noticed; more inputs take more time",
)
