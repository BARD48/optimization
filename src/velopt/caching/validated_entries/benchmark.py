"""Many questions, a few of which are answered with nothing at the first attempt."""

from __future__ import annotations

import random
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.caching.validated_entries import ValidatedCache
from velopt.caching.validated_entries.baseline import TrustingCache

QUESTIONS = 100
UNLUCKY = frozenset(range(0, QUESTIONS, 10))
SOURCE = zlib.compress(b"some text to look at " * 500)


@dataclass(frozen=True)
class Outcome:
    good_answers: list[str]
    empty_answers: int
    computed: int


def _with(make: Callable[[], Any]) -> Callable[[list[int]], Outcome]:
    def run(asked: list[int]) -> Outcome:
        cache = make()
        attempts = [0] * QUESTIONS

        def compute(question: int) -> str:
            attempts[question] += 1
            text = zlib.decompress(SOURCE)
            if question in UNLUCKY and attempts[question] == 1:
                return ""  # a hiccup of the source: no error, but nothing to use either
            return f"{question}: {zlib.crc32(text)}"

        good, empty = [], 0
        for question in asked:
            answer = cache.get_or_compute(question, lambda question=question: compute(question))
            if question in UNLUCKY:
                empty += not answer
            else:
                good.append(answer)
        return Outcome(good, empty, sum(attempts))

    return run


def questions(count: int, seed: int = 1) -> list[int]:
    pick = random.Random(seed)
    return [pick.randrange(QUESTIONS) for _ in range(count)]


SUITE = Suite(
    technique="caching.validated_entries",
    variants=(
        Variant("store anything", _with(TrustingCache)),
        Variant("check before and after", _with(lambda: ValidatedCache(useful=bool, valid=bool))),
    ),
    datasets={
        "small": lambda: questions(1_000),
        "medium": lambda: questions(10_000),
        "large": lambda: questions(100_000),
    },
    equivalent=lambda expected, result: expected.good_answers == result.good_answers,
    observe=lambda r: {"empty_answers": r.empty_answers, "computed": r.computed},
    time_is_secondary=True,
    notes="empty_answers: how often a caller got nothing for one of the questions whose first "
    "attempt failed; the answers to all others must be equal",
)
