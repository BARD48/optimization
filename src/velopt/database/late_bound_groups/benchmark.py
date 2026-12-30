"""A few joins and leaves, each followed by searches: expanded records against group names."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.database.late_bound_groups import baseline, optimized

Records = dict[int, tuple[frozenset[str], frozenset[str]]]


@dataclass(frozen=True)
class World:
    members: dict[str, frozenset[str]]
    records: Records
    #: (team, its new members, somebody who then searches)
    changes: tuple[tuple[str, frozenset[str], str], ...]


@dataclass(frozen=True)
class Seen:
    results: list[list[int]]
    rewritten: int
    changes: int


def world(records: int, teams: int = 20, seed: int = 1) -> World:
    pick = random.Random(seed)
    users = [f"user-{n}" for n in range(teams * 5)]
    members = {f"team-{n}": frozenset(pick.sample(users, 6)) for n in range(teams)}
    for n in range(4):
        members[f"dept-{n}"] = frozenset(f"team-{t}" for t in range(n, teams, 4))
    names = list(members)
    made = {
        key: (
            frozenset(pick.sample(names, 2)),
            frozenset(pick.sample(names, 1)) if pick.random() < 0.1 else frozenset(),
        )
        for key in range(records)
    }
    changes = []
    for _ in range(8):
        team, user = f"team-{pick.randrange(teams)}", pick.choice(users)
        changes.append((team, members[team] ^ {user}, user))
    return World(members, made, tuple(changes))


def _expanded(data: tuple[World, baseline.ExpandedIndex]) -> Seen:
    made, index = data
    before = index.rewritten
    results = []
    for team, names, user in made.changes:
        index.set_members(team, names)
        results.append(index.visible(user))
    rewritten = index.rewritten - before
    for team, _, _ in made.changes:  # leave the data as it was for the next run
        index.members[team] = set(made.members[team])
    index.readers = {key: index._expand(key) for key in index.records}
    return Seen(results, rewritten, len(made.changes))


def _late(made: World) -> Seen:
    members = dict(made.members)

    def direct(identity: str) -> list[str]:
        return [group for group, names in members.items() if identity in names]

    def parents(groups: frozenset[str]) -> dict[str, list[str]]:
        return {g: [p for p, names in members.items() if g in names] for g in groups}

    resolver = optimized.GroupResolver(direct, parents)
    results = []
    for team, names, user in made.changes:
        members[team] = names
        held = resolver.principals(user)
        results.append(
            [key for key, rule in made.records.items() if optimized.may_see(held, *rule)]
        )
    return Seen(results, 0, len(made.changes))


def _indexed(made: World) -> tuple[World, baseline.ExpandedIndex]:
    return made, baseline.ExpandedIndex(made.members, made.records)


def _sized(records: int) -> Callable[[], World]:
    return lambda: world(records)


SUITE = Suite(
    technique="database.late_bound_groups",
    variants=(
        Variant("expanded records", _expanded, _indexed),
        Variant("group names", _late),
    ),
    datasets={"small": _sized(100), "medium": _sized(1_000), "large": _sized(5_000)},
    equivalent=lambda a, b: a.results == b.results,
    observe=lambda seen: {"records_rewritten_per_change": seen.rewritten / seen.changes},
    time_is_secondary=True,
    notes="each run: eight membership changes, each followed by one search of one user",
)
