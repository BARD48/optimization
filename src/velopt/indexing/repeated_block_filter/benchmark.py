"""Pages with a header, a menu and a footer, stored line by line and searched."""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import NamedTuple

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.indexing.repeated_block_filter import baseline
from velopt.indexing.repeated_block_filter.optimized import FilteredPages, page_furniture

MENU = [f"{name} section" for name in ("HOME", "NEWS", "SHOP", "HELP", "TEAM", "MAPS", "JOBS")]


class Case(NamedTuple):
    sources: list[list[str]]
    queries: list[tuple[str, ...]]


class Outcome(NamedTuple):
    answers: list[list[tuple[int, int, int]]]  # for each query: matches, source, page
    lines: int
    characters: int


def make(sources: int, pages: int, seed: int = 1) -> Case:
    """The furniture is in capitals or mixed with digits, the queries are words of the bodies."""
    pick = random.Random(seed)
    pool = words(4000, seed)
    made = []
    for source in range(sources):
        texts = []
        for page in range(pages):
            body = [" ".join(pick.choices(pool, k=9)) for _ in range(pick.randint(8, 16))]
            head = [f"HANDBOOK NUMBER {source}", *MENU]
            texts.append("\n".join([*head, *body, "ALL RIGHTS RESERVED", f"{page + 1} / {pages}"]))
        made.append(texts)
    return Case(made, [tuple(pick.sample(pool, 3)) for _ in range(40)])


def _search(
    stored: list[tuple[int, int, str]], query: tuple[str, ...]
) -> list[tuple[int, int, int]]:
    """The ten pages with the most lines that hold a word of the query; every line is compared."""
    matches: dict[tuple[int, int], int] = {}
    for source, page, line in stored:
        if any(word in line for word in query):
            matches[source, page] = matches.get((source, page), 0) + 1
    return sorted((-count, *place) for place, count in matches.items())[:10]


def _with(prepare: Callable[[list[str]], FilteredPages]) -> Callable[[Case], Outcome]:
    def run(case: Case) -> Outcome:
        stored = [
            (source, page, line)
            for source, pages in enumerate(case.sources)
            for page, text in enumerate(prepare(pages).texts())
            for line in text.splitlines()
        ]
        answers = [_search(stored, query) for query in case.queries]
        return Outcome(answers, len(stored), sum(len(line) for _, _, line in stored))

    return run


SUITE = Suite(
    technique="indexing.repeated_block_filter",
    variants=(
        Variant("all lines", _with(baseline.keep_everything)),
        Variant("without furniture", _with(page_furniture)),
    ),
    datasets={
        "small": lambda: make(2, 15),
        "medium": lambda: make(6, 30),
        "large": lambda: make(15, 50),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {
        "lines_stored": outcome.lines,
        "characters_stored": outcome.characters,
    },
    notes="filtering, storing and forty searches together; the queries ask for words of the text",
)
