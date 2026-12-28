"""Ordinary expressions with a few huge ones among them: evaluate then check, or check first."""

from __future__ import annotations

import random
from collections.abc import Callable

from velopt.bench import Suite, Variant
from velopt.reliability.size_prediction.baseline import eval_then_check
from velopt.reliability.size_prediction.optimized import TooLarge, bounded_eval

Results = list[int | float | str]


def expressions(count: int, huge: int, exponent: int) -> list[str]:
    pick = random.Random(count)
    ordinary = []
    for _ in range(count):
        parts = [str(pick.randint(1, 999))]
        for _ in range(pick.randint(1, 8)):
            parts += [pick.choice(["+", "-", "*", "//", "%", "/"]), str(pick.randint(1, 99))]
        ordinary.append(" ".join(parts))
    large = [
        pick.choice([f"{base}**{exponent}", f"{base} << {exponent * 8}", f"'ab' * {exponent * 9}"])
        for base in range(3, 3 + huge)
    ]
    mixed = ordinary + large
    pick.shuffle(mixed)
    return mixed


def _each(evaluate: Callable[[str], int | float | str]) -> Callable[[list[str]], Results]:
    def run(work: list[str]) -> Results:
        results: Results = []
        for expression in work:
            try:
                results.append(evaluate(expression))
            except TooLarge:
                results.append("(too large)")
        return results

    return run


SUITE = Suite(
    technique="reliability.size_prediction",
    variants=(
        Variant("evaluate, then check", _each(eval_then_check)),
        Variant("predict the size", _each(bounded_eval)),
    ),
    datasets={
        "small": lambda: expressions(50, 6, 60_000),
        "medium": lambda: expressions(200, 6, 200_000),
        "large": lambda: expressions(1000, 6, 500_000),
    },
    observe=lambda results: {"refused": results.count("(too large)")},
)
