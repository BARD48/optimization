"""Sentences searched in a text with a few changed words: every window, or the promising ones."""

from __future__ import annotations

import random
from collections.abc import Callable
from functools import partial

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.indexing.positional_windows import baseline, optimized
from velopt.indexing.positional_windows.optimized import SimilarWindow

Data = tuple[list[str], list[list[str]]]
Find = Callable[[list[str], list[list[str]], int], list[SimilarWindow]]


def _data(count: int, patterns: int) -> Data:
    """Patterns of 5 to 12 words cut from the text; up to three words of each are replaced."""
    pick = random.Random(count)
    text = words(count, seed=count)
    chosen = []
    for _ in range(patterns):
        size = pick.randint(5, 12)
        start = pick.randrange(count - size)
        pattern = text[start : start + size]
        for place in pick.sample(range(size), pick.randrange(4)):
            pattern[place] = pick.choice(text)
        chosen.append(pattern)
    return text, chosen


def _run(find: Find, max_differences: int, data: Data) -> list[SimilarWindow]:
    return find(*data, max_differences)


SUITE = Suite(
    technique="indexing.positional_windows",
    variants=(
        Variant("every window", partial(_run, baseline.find_similar_windows, 2)),
        Variant("windows sharing a rare word", partial(_run, optimized.find_similar_windows, 2)),
    ),
    datasets={
        "small": lambda: _data(2_000, 10),
        "medium": lambda: _data(8_000, 12),
        "large": lambda: _data(20_000, 20),
    },
    observe=lambda found: {"windows_found": len(found)},
    notes="at most two differences are allowed",
)
