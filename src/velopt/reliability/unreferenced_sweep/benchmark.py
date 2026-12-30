"""A store with replaced versions, and jobs whose record is written a little after their object."""

from __future__ import annotations

import random
from bisect import bisect_right
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.reliability.unreferenced_sweep.baseline import delete_unnamed
from velopt.reliability.unreferenced_sweep.optimized import (
    StoredObject,
    UnreferencedReport,
    sweep_unreferenced,
)

HOUR = 3600.0
NOW = 1_000 * HOUR
PREFIX = "previews/"


class MemoryStore:
    """A store in a dictionary that lists its names in order, a page at a time."""

    def __init__(self, objects: Iterable[StoredObject], page_size: int = 100) -> None:
        self.objects = {item.name: item for item in objects}
        self.page_size = page_size
        self.requests = 0

    def page(self, prefix: str, token: str | None) -> tuple[Sequence[StoredObject], str | None]:
        self.requests += 1
        names = sorted(name for name in self.objects if name.startswith(prefix))
        start = 0 if token is None else bisect_right(names, token)
        chosen = names[start : start + self.page_size]
        more = start + self.page_size < len(names)
        return [self.objects[name] for name in chosen], chosen[-1] if more else None

    def modified(self, name: str) -> float | None:
        self.requests += 1
        item = self.objects.get(name)
        return None if item is None else item.modified

    def delete(self, name: str) -> None:
        self.requests += 1
        self.objects.pop(name, None)


@dataclass(frozen=True)
class World:
    objects: list[StoredObject]
    #: Named when the sweep reads the records.
    named: frozenset[str]
    #: Named soon afterwards: by jobs that have written their object already, or by an undo.
    named_later: frozenset[str]


@dataclass(frozen=True)
class Outcome:
    world: World
    left: frozenset[str]
    requests: int

    @property
    def lost(self) -> int:
        """Objects that a record names and that are gone."""
        return len((self.world.named | self.world.named_later) - self.left)


def make_world(documents: int, seed: int = 1) -> World:
    pick = random.Random(seed)
    objects: list[StoredObject] = []
    named: set[str] = set()
    later: set[str] = set()
    for number in range(documents):
        versions = pick.choice((1, 1, 2, 3))
        for version in range(1, versions + 1):
            name = f"{PREFIX}{number}/{version}.png"
            newest = version == versions
            running = newest and pick.random() < 0.05  # its record comes in a moment
            age = pick.uniform(0, 1) if running else pick.uniform(24, 900)
            objects.append(StoredObject(name, pick.randint(1000, 90_000), NOW - age * HOUR))
            if running or (not newest and pick.random() < 0.01):
                later.add(name)
            elif newest:
                named.add(name)
    return World(objects, frozenset(named), frozenset(later))


def _usual(world: World, store: MemoryStore) -> UnreferencedReport:
    return delete_unnamed(store, lambda: world.named, prefix=PREFIX)


def _careful(world: World, store: MemoryStore) -> UnreferencedReport:
    return sweep_unreferenced(
        store,
        lambda: world.named,
        lambda name: name in world.named or name in world.named_later,
        prefix=PREFIX,
        grace=24 * HOUR,
        limit=len(world.objects),
        dry_run=False,
        clock=lambda: NOW,
    )


def _through(
    sweep: Callable[[World, MemoryStore], UnreferencedReport],
) -> Callable[[World], Outcome]:
    def run(world: World) -> Outcome:
        store = MemoryStore(world.objects, page_size=1000)
        sweep(world, store)
        return Outcome(world, frozenset(store.objects), store.requests)

    return run


def agree(expected: Outcome, result: Outcome) -> bool:
    """Both removed the same garbage, and what the first one left is left by the second one too."""
    world = expected.world
    garbage = {item.name for item in world.objects} - world.named - world.named_later
    return not (garbage & expected.left or garbage & result.left) and expected.left <= result.left


SUITE = Suite(
    technique="reliability.unreferenced_sweep",
    variants=(
        Variant("delete what is not named", _through(_usual)),
        Variant("grace and a second look", _through(_careful)),
    ),
    datasets={
        "small": lambda: make_world(500),
        "medium": lambda: make_world(5_000),
        "large": lambda: make_world(20_000),
    },
    equivalent=agree,
    observe=lambda outcome: {"lost_objects": outcome.lost, "requests": outcome.requests},
    time_is_secondary=True,
    notes="lost objects are named by a record that is written while or shortly after the sweep",
)
