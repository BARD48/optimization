"""Lookups in a small database table; a part of the names that are asked for is not in it."""

from __future__ import annotations

import random
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.caching.negative_cache import Absent, NegativeCache
from velopt.caching.negative_cache.baseline import HitsOnlyCache


@dataclass(frozen=True)
class Outcome:
    answers: list[str | None]
    queries: int


def names(count: int, seed: int = 1) -> list[str]:
    """Four in ten lookups are for one of thirty names that do not exist."""
    pick = random.Random(seed)
    return [
        f"missing-{pick.randrange(30)}" if pick.random() < 0.4 else f"name-{pick.randrange(100)}"
        for _ in range(count)
    ]


def _with(make: Callable[[], Any]) -> Callable[[list[str]], Outcome]:
    def run(asked: list[str]) -> Outcome:
        database = sqlite3.connect(":memory:")
        try:
            database.execute("CREATE TABLE item (name TEXT, detail TEXT)")
            rows = [(f"name-{number}", f"detail {number}") for number in range(200)]
            database.executemany("INSERT INTO item VALUES (?, ?)", rows)
            queries = 0
            cache = make()

            def load(name: str) -> str:
                nonlocal queries
                queries += 1
                row = database.execute("SELECT detail FROM item WHERE name = ?", (name,)).fetchone()
                if row is None:
                    raise Absent(name)
                return row[0]

            answers: list[str | None] = []
            for name in asked:
                try:
                    answers.append(cache.get(name, lambda name=name: load(name)))
                except Absent:
                    answers.append(None)
            return Outcome(answers, queries)
        finally:
            database.close()

    return run


SUITE = Suite(
    technique="caching.negative_cache",
    variants=(
        Variant("found values only", _with(lambda: HitsOnlyCache(ttl=600))),
        Variant("absence too", _with(lambda: NegativeCache(ttl=600, absent_ttl=30))),
    ),
    datasets={
        "small": lambda: names(500),
        "medium": lambda: names(5_000),
        "large": lambda: names(50_000),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda r: {"queries": r.queries},
    notes="the source is a local table; a remote one makes each saved query worth more",
)
