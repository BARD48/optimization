"""Many sync runs against a source that now and then looks empty or half gone."""

from __future__ import annotations

import random
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.reliability.mass_change_guard.baseline import deletions
from velopt.reliability.mass_change_guard.optimized import guard_deletions


@dataclass(frozen=True)
class Run:
    existing: list[str]
    present: list[str]
    accident: bool


@dataclass(frozen=True)
class Applied:
    """For each run, what was deleted; ``None`` when the deletion was held back."""

    deleted: list[frozenset[str] | None]
    lost_by_accident: int


def runs(count: int, items: int) -> list[Run]:
    pick = random.Random(items)
    made = []
    for number in range(count):
        existing = [f"document/{number}/{item}" for item in range(items)]
        accident = number % 5 == 4
        if accident:
            present = existing[: pick.choice([0, items // 2])]
        else:
            gone = set(pick.sample(range(items), items // 50))
            present = [name for index, name in enumerate(existing) if index not in gone]
        made.append(Run(existing, present, accident))
    return made


def _applied(work: list[Run], deleted: list[frozenset[str] | None]) -> Applied:
    lost = sum(len(ids or ()) for run, ids in zip(work, deleted, strict=True) if run.accident)
    return Applied(deleted, lost)


def _always(work: list[Run]) -> Applied:
    return _applied(work, [deletions(run.existing, run.present) for run in work])


def _guarded(work: list[Run]) -> Applied:
    decisions = [guard_deletions(run.existing, run.present) for run in work]
    return _applied(work, [decision.delete if decision.allowed else None for decision in decisions])


SUITE = Suite(
    technique="reliability.mass_change_guard",
    variants=(Variant("apply the difference", _always), Variant("guard it", _guarded)),
    datasets={
        "small": lambda: runs(10, 1_000),
        "medium": lambda: runs(20, 10_000),
        "large": lambda: runs(20, 50_000),
    },
    equivalent=lambda a, b: all(
        ours is None or ours == usual for usual, ours in zip(a.deleted, b.deleted, strict=True)
    ),
    observe=lambda applied: {
        "lost_by_accident": applied.lost_by_accident,
        "held_back": applied.deleted.count(None),
    },
    time_is_secondary=True,
    notes="every run that is not held back must delete exactly the same items",
)
