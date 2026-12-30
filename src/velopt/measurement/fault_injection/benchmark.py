"""Failing calls made by hand against a plan, when some faults never reach their target."""

from __future__ import annotations

import random
from collections.abc import Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.fault_injection import baseline, optimized

READS = 20


@dataclass(frozen=True)
class Runs:
    values: tuple[tuple[int, ...], ...]
    accepted_without_effect: int


class Client:
    """Reads through a cache and tries again once: repeated keys never reach the source."""

    def __init__(self, keys: list[int]) -> None:
        self.keys, self.cache = keys, dict[int, int]()

    def fetch(self, key: int) -> int:
        return key * key

    def read_all(self) -> tuple[int, ...]:
        for key in self.keys:
            if key not in self.cache:
                try:
                    self.cache[key] = self.fetch(key)
                except ConnectionError:
                    self.cache[key] = self.fetch(key)
        return tuple(self.cache[key] for key in self.keys)


def _plans(count: int, seed: int = 1) -> list[tuple[list[int], int]]:
    """The keys of a run, and the number of the call that is to fail."""
    pick = random.Random(seed)
    return [
        ([pick.randrange(12) for _ in range(READS)], pick.randint(1, READS)) for _ in range(count)
    ]


def _by_hand(plans: list[tuple[list[int], int]]) -> Runs:
    values, blind = [], 0
    for keys, call in plans:
        client = Client(keys)
        client.fetch = baseline.failing(client.fetch, call)  # type: ignore[method-assign]
        values.append(client.read_all())
        blind += call > len(client.cache)  # nothing in the run itself tells
    return Runs(tuple(values), blind)


def _planned(plans: list[tuple[list[int], int]]) -> Runs:
    values, blind = [], 0
    for keys, call in plans:
        client = Client(keys)
        try:
            with optimized.FaultPlan(optimized.Fault("fetch", "error", calls=(call,))) as plan:
                plan.patch(client, "fetch")
                values.append(client.read_all())
            blind += not plan.effects
        except optimized.PlanInvalid:
            continue  # rejected, as it should be
    return Runs(tuple(values), blind)


def _facts(runs: Runs) -> Mapping[str, float]:
    return {"runs": len(runs.values), "accepted_without_effect": runs.accepted_without_effect}


SUITE = Suite(
    technique="measurement.fault_injection",
    variants=(Variant("failing by hand", _by_hand), Variant("fault plan", _planned)),
    datasets={
        "small": lambda: _plans(100),
        "medium": lambda: _plans(1_000),
        "large": lambda: _plans(6_000),
    },
    equivalent=lambda a, b: a.values == b.values,
    observe=_facts,
    time_is_secondary=True,
    notes="accepted_without_effect: runs that passed although their fault was never triggered",
)
