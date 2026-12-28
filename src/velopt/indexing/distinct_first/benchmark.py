"""Words of a text folded, stripped of accents and counted; and the case where all are different."""

from __future__ import annotations

import unicodedata
from collections.abc import Callable, Iterable
from functools import partial

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.indexing.distinct_first import baseline, optimized

Count = Callable[[Iterable[str], Callable[[str], str]], dict[str, int]]


def fold(word: str) -> str:
    """Lower case without accents."""
    letters = unicodedata.normalize("NFKD", word.casefold())
    return "".join(letter for letter in letters if not unicodedata.combining(letter))


def _all_different(count: int) -> list[str]:
    return [f"{word}{number}" for number, word in enumerate(words(count))]


def _run(count: Count, values: list[str]) -> list[tuple[str, int]]:
    return list(count(values, fold).items())


SUITE = Suite(
    technique="indexing.distinct_first",
    variants=(
        Variant("every occurrence", partial(_run, baseline.transform_counts)),
        Variant("different values only", partial(_run, optimized.transform_counts)),
    ),
    datasets={
        "small": partial(words, 5_000),
        "medium": partial(words, 50_000),
        "large": partial(words, 150_000),
        "all_different": partial(_all_different, 20_000),
    },
    observe=lambda counts: {"different_results": len(counts)},
    notes="counts and their order are compared; all_different is the worst case",
)
