"""Many rounds over four sources whose dates are exact, whole days, never updated, or always new."""

from __future__ import annotations

import hashlib
import random
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from velopt.bench import Suite, Variant
from velopt.io.trusted_change_list import baseline, optimized

START = 1_700_000_000.0
STEP = 3 * 86_400.0
SOURCES = ("exact", "days", "frozen", "always new")


@dataclass(frozen=True)
class World:
    """``changes[item]`` holds the times of its changes, in order; every source has the same."""

    rounds: int
    changes: list[list[float]]


@dataclass(frozen=True)
class Outcome:
    changed: list[tuple[int, str, list[str]]]
    fetches: int


def make_world(items: int, rounds: int) -> World:
    """One item in ten changes now and then; the others stay as they are."""
    pick = random.Random(items)
    changes = []
    for item in range(items):
        count = rounds // 6 if item % 10 == 0 else 0
        moments = [START - 90 * 86400.0]
        moments += sorted(START + pick.uniform(0, rounds * STEP) for _ in range(count))
        changes.append(moments)
    return World(rounds, changes)


class _Site:
    """Answers for one round. Counts how often content is fetched."""

    def __init__(self, world: World) -> None:
        self.world, self.now, self.fetches = world, START, 0

    def _past(self, item: str) -> list[float]:
        return [moment for moment in self.world.changes[int(item)] if moment <= self.now]

    def stated(self, source: str, item: str) -> str:
        moment = {"frozen": START - 90 * 86400.0, "always new": self.now}.get(source)
        moment = self._past(item)[-1] if moment is None else moment
        text = datetime.fromtimestamp(moment, UTC).isoformat(timespec="seconds")
        return text[:10] if source == "days" else text

    def fetch(self, source: str, item: str) -> bytes:
        self.fetches += 1
        return f"{source} {item} version {len(self._past(item))} ".encode() * 100


def _rounds(world: World, one: Callable[[_Site, str, list[str]], list[str]]) -> Outcome:
    site = _Site(world)
    items = [str(number) for number in range(len(world.changes))]
    found = []
    for number in range(world.rounds):
        site.now = START + number * STEP
        found += [(number, source, one(site, source, items)) for source in SOURCES]
    return Outcome(found, site.fetches)


def _ask_all(world: World) -> Outcome:
    follower = baseline.AskAll()
    return _rounds(world, lambda site, source, items: follower.round(source, items, site.fetch))


def _trusting(world: World) -> Outcome:
    trust = optimized.ChangeListTrust(recheck_after=60 * 86_400.0)
    known: dict[tuple[str, str], tuple[float, bytes]] = {}

    def one(site: _Site, source: str, items: list[str]) -> list[str]:
        changed = []
        for item in items:
            stated = site.stated(source, item)
            last_fetch, old = known.get((source, item), (None, b""))
            if not trust.must_fetch(source, stated, last_fetch, site.now):
                continue
            digest = hashlib.sha256(site.fetch(source, item)).digest()
            trust.learn(source, stated, last_fetch, changed=digest != old)
            known[source, item] = (site.now, digest)
            if digest != old:
                changed.append(item)
        return changed

    return _rounds(world, one)


SUITE = Suite(
    technique="io.trusted_change_list",
    variants=(Variant("fetch everything", _ask_all), Variant("trust proven dates", _trusting)),
    datasets={
        "small": lambda: make_world(20, 20),
        "medium": lambda: make_world(100, 40),
        "large": lambda: make_world(200, 60),
    },
    equivalent=lambda expected, result: expected.changed == result.changed,
    observe=lambda result: {"fetches": result.fetches},
    time_is_secondary=True,
    notes="fetching is a function call here; over a network each fetch is a request",
)
