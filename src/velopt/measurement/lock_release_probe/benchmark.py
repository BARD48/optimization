"""Guessing from the language against trying it out, on calls whose behaviour is known."""

from __future__ import annotations

import hashlib
import random
import sys
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.measurement.lock_release_probe import baseline, optimized


@dataclass(frozen=True)
class Case:
    name: str
    function: Callable[..., Any]
    call: Callable[[], object]
    releases: bool


def python_loop(count: int) -> int:
    total = 0
    for number in range(count):
        total += number
    return total


_BLOCK = bytes(4 << 20)
_NUMBERS = random.Random(1).sample(range(1_000_000), 50_000)

CASES = {
    case.name: case
    for case in (
        Case("hash of a large block", hashlib.sha256, lambda: hashlib.sha256(_BLOCK), True),
        Case("a loop in Python", python_loop, lambda: python_loop(100_000), False),
        Case("sorting a list", sorted, lambda: sorted(_NUMBERS), False),
        Case("sleeping", time.sleep, lambda: time.sleep(0.005), True),
        Case("sum over a list", sum, lambda: sum(_NUMBERS), False),
    )
}
#: The language gives the right answer for these.
EASY = ("hash of a large block", "a loop in Python")


@dataclass(frozen=True)
class Answers:
    given: dict[str, bool | None]
    wrong: int


def _answers(names: list[str], ask: Callable[[Case], bool | None]) -> Answers:
    given = {name: ask(CASES[name]) for name in names}
    has_lock = getattr(sys, "_is_gil_enabled", lambda: True)()
    wrong = sum(
        answer is not (CASES[name].releases or not has_lock) for name, answer in given.items()
    )
    return Answers(given, wrong)


def _guess(names: list[str]) -> Answers:
    return _answers(names, lambda case: baseline.releases_lock(case.function))


def _try(names: list[str]) -> Answers:
    return _answers(names, lambda case: optimized.releases_lock(case.call).releases)


def same_on_easy_ones(expected: Answers, result: Answers) -> bool:
    """Neither may be wrong about the two calls for which the language tells.

    The trial may leave one open when other programs use the processors; ``wrong_answers`` counts
    that too. Without a lock every call gives it up.
    """
    if not getattr(sys, "_is_gil_enabled", lambda: True)():
        return all(result.given.values())
    return all(result.given[name] in (expected.given[name], None) for name in EASY)


def _facts(answers: Answers) -> Mapping[str, float]:
    return {"wrong_answers": answers.wrong, "of": len(answers.given)}


SUITE = Suite(
    technique="measurement.lock_release_probe",
    variants=(Variant("guess from the language", _guess), Variant("try it out", _try)),
    datasets={
        "small": lambda: list(EASY),
        "medium": lambda: [*EASY, "sorting a list"],
        "large": lambda: list(CASES),
    },
    equivalent=same_on_easy_ones,
    observe=_facts,
    time_is_secondary=True,
    notes="wrong_answers: known behaviour missed or left open; a trial takes time by design",
)
