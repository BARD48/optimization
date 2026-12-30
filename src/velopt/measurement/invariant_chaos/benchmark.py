"""Known cases against random ones, on a small store with and without a planted mistake."""

from __future__ import annotations

import random
from collections.abc import Mapping
from dataclasses import dataclass
from functools import partial

from velopt.bench import Suite, Variant
from velopt.measurement.invariant_chaos import baseline, optimized
from velopt.measurement.invariant_chaos.optimized import Action, ChaosReport, Invariant

MISTAKES = ("forgets deletes", "keeps the first value", "recovers only once")


class SmallStore:
    """Values in memory, with a log and a snapshot that survive a crash.

    ``confirmed`` is what the store has promised to its users.
    """

    def __init__(self, mistake: str | None = None) -> None:
        self._mistake = mistake
        self.memory: dict[str, int] = {}
        self.snapshot: dict[str, int] = {}
        self.log: list[tuple[str, int | None]] = []
        self.confirmed: dict[str, int] = {}

    def put(self, key: str, value: int) -> None:
        self.log.append((key, value))
        self.memory[key] = self.confirmed[key] = value

    def delete(self, key: str) -> None:
        if key not in self.memory:
            return
        in_log = any(name == key for name, _ in self.log)
        if in_log or self._mistake != "forgets deletes":
            self.log.append((key, None))  # without it the key comes back from the snapshot
        del self.memory[key], self.confirmed[key]

    def compact(self) -> None:
        """Put everything into the snapshot and begin a new log."""
        state = dict(self.memory)
        if self._mistake == "keeps the first value":
            for key, value in reversed(self.log):
                if key in state and value is not None:
                    state[key] = value
        self.snapshot, self.log = state, []

    def crash(self) -> None:
        """Lose the memory and build it again from what is left."""
        self.memory = dict(self.snapshot)
        for key, value in self.log:
            if value is None:
                self.memory.pop(key, None)
            else:
                self.memory[key] = value
        if self._mistake == "recovers only once":
            self.log = []


def _key(pick: random.Random) -> str:
    return pick.choice("abc")


OPERATIONS: Mapping[str, Action[SmallStore]] = {
    "put": lambda store, pick: store.put(_key(pick), pick.randrange(100)),
    "delete": lambda store, pick: store.delete(_key(pick)),
    "compact": lambda store, pick: store.compact(),
}
FAULTS: Mapping[str, Action[SmallStore]] = {"crash": lambda store, pick: store.crash()}
INVARIANTS: Mapping[str, Invariant[SmallStore]] = {
    "nothing confirmed is lost": lambda store: store.memory == store.confirmed
}
KNOWN_CASES = (
    ("put", "crash"),
    ("put", "delete", "crash"),
    ("put", "compact", "crash"),
    ("put", "put", "delete", "put", "compact", "delete"),
)


def search(mistake: str | None, runs: int = 100, seed: int = 0) -> ChaosReport:
    return optimized.run_chaos(
        lambda: SmallStore(mistake), OPERATIONS, FAULTS, INVARIANTS, runs=runs, seed=seed
    )


@dataclass(frozen=True)
class Found:
    broken: Mapping[str, bool]


def _known(runs: int) -> Found:
    actions = {**OPERATIONS, **FAULTS}
    return Found(
        {
            str(mistake): bool(
                baseline.run_known_cases(
                    partial(SmallStore, mistake), actions, INVARIANTS, KNOWN_CASES
                )
            )
            for mistake in (None, *MISTAKES)
        }
    )


def _random(runs: int) -> Found:
    return Found(
        {str(mistake): search(mistake, runs).failure is not None for mistake in (None, *MISTAKES)}
    )


def _facts(found: Found) -> Mapping[str, float]:
    return {"mistakes_found": sum(found.broken.values()), "of": len(MISTAKES)}


SUITE = Suite(
    technique="measurement.invariant_chaos",
    variants=(Variant("known cases", _known), Variant("random steps", _random)),
    datasets={"small": lambda: 20, "medium": lambda: 200, "large": lambda: 1_000},
    equivalent=lambda a, b: not a.broken["None"] and not b.broken["None"],
    observe=_facts,
    time_is_secondary=True,
    notes="mistakes_found: stores with a planted mistake that were found out; most of the time "
    "goes into the store without one, which is played to the end",
)
