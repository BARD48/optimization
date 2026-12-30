"""A made-up site with rich families and one that repeats itself."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.concurrency.distinct_yield import baseline, optimized

QUOTA = 500


@dataclass(frozen=True)
class Outcome:
    found: frozenset[bytes]
    fetched: int


def _content(family: str, number: int) -> bytes:
    if family == "calendar":
        return b"month %d" % (number % 3)
    return f"{family} {number}".encode()


def _run(make: Callable[[], Any]) -> Callable[[tuple[tuple[str, ...], int]], Outcome]:
    def run(site: tuple[tuple[str, ...], int]) -> Outcome:
        families, size = site
        gate, found, fetched = make(), set(), 0
        for number in range(size):
            for family in families:
                verdict = gate.admit(f"https://example.org/{family}?page={number}")
                if verdict.allowed:
                    content = _content(family, number)
                    gate.record(verdict, content)
                    found.add(content)
                    fetched += 1
        return Outcome(frozenset(found), fetched)

    return run


SUITE = Suite(
    technique="concurrency.distinct_yield",
    variants=(
        Variant("a fixed quota per shape", _run(lambda: baseline.FixedQuota(QUOTA))),
        Variant("closed when nothing new comes", _run(optimized.DistinctYield)),
    ),
    datasets={
        "small": lambda: (("articles", "calendar"), 400),
        "medium": lambda: (("articles", "calendar"), 3000),
        "large": lambda: (("articles", "calendar"), 20_000),
        "no_repeats": lambda: (("articles", "reviews"), 400),
    },
    equivalent=lambda expected, result: expected.found <= result.found,
    observe=lambda outcome: {"fetched": outcome.fetched, "distinct_contents": len(outcome.found)},
    time_is_secondary=True,
    notes="what matters is what was found and how many fetches it took; the quota stops rich "
    "families early, so more fetches can mean more found. 'no_repeats' has nothing to save",
)
