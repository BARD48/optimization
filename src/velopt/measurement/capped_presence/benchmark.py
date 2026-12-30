"""A set of names against capped digests, for visitors who come back several times."""

from __future__ import annotations

import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.capped_presence import baseline, optimized

CAP = 10_000


@dataclass(frozen=True)
class Count:
    count: int
    exact: bool
    names_kept: int


def _visits(users: int) -> list[str]:
    pick = random.Random(users)
    names = [f"user-{pick.getrandbits(64):016x}@example.test" for _ in range(users)]
    visits = names * 3
    pick.shuffle(visits)
    return visits


def _names(visits: Sequence[str]) -> Count:
    counter = baseline.PresenceSet(clock=lambda: 0.0)
    for name in visits:
        counter.seen(name)
    return Count(counter.count(), True, len(counter.last_seen))


def _digests(visits: Sequence[str]) -> Count:
    counter = optimized.PresenceCounter(cap=CAP, clock=lambda: 0.0)
    for name in visits:
        counter.seen(name)
    presence = counter.presence()
    return Count(presence.count, presence.exact, 0)


def agrees(expected: Count, result: Count) -> bool:
    """Equal up to the cap; above it a lower limit that says so."""
    if result.exact:
        return expected.count == result.count
    return result.count == CAP < expected.count


def _facts(count: Count) -> Mapping[str, float]:
    return {"count": count.count, "exact": count.exact, "names_kept": count.names_kept}


SUITE = Suite(
    technique="measurement.capped_presence",
    variants=(Variant("set of names", _names), Variant("capped digests", _digests)),
    datasets={
        "small": lambda: _visits(2_000),
        "medium": lambda: _visits(8_000),
        "large": lambda: _visits(60_000),
    },
    equivalent=agrees,
    observe=_facts,
    time_is_secondary=True,
    notes="the large data set has more users than the cap; the digest makes each visit slower",
)
