"""A large index that is rebuilt several times; the peak is what matters."""

from __future__ import annotations

import weakref
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.caching.release_before_rebuild import ExclusiveSnapshot
from velopt.caching.release_before_rebuild.baseline import SwappedSnapshot

REBUILDS = 4


class Index(dict[int, str]):
    """A dictionary that can be watched through a weak reference."""


@dataclass(frozen=True)
class Outcome:
    totals: list[int]
    most_alive: int


def _with(make: Callable[..., Any]) -> Callable[[int], Outcome]:
    def run(entries: int) -> Outcome:
        now = [0.0]
        built: list[weakref.ref[Index]] = []
        most = 0

        def build(version: str) -> Index:
            nonlocal most
            index = Index((number, f"{version} {number}") for number in range(entries))
            built.append(weakref.ref(index))
            most = max(most, sum(ref() is not None for ref in built))
            return index

        snapshot = make(build, max_age=10, clock=lambda: now[0])
        totals = []
        for _ in range(REBUILDS):
            index = snapshot.get("row")
            totals.append(sum(map(len, index.values())))
            del index
            now[0] += 10
        return Outcome(totals, most)

    return run


SUITE = Suite(
    technique="caching.release_before_rebuild",
    variants=(
        Variant("build, then swap", _with(SwappedSnapshot)),
        Variant("release, then build", _with(ExclusiveSnapshot)),
    ),
    datasets={"small": lambda: 5_000, "medium": lambda: 50_000, "large": lambda: 300_000},
    equivalent=lambda expected, result: expected.totals == result.totals,
    observe=lambda r: {"most_alive_at_once": r.most_alive},
    time_is_secondary=True,
    notes="compare the python peak; the number of indexes alive at once explains it",
)
