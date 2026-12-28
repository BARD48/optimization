"""Judge a late step by the outputs it changed, not by all of them.

A step at the end of a pipeline touches one answer in ten. Scoring all answers of both versions
costs twenty scores for each one that can differ, and if the scorer is not perfectly repeatable,
the noise of the nine untouched ones is larger than the effect. An output that did not change has a
difference of exactly zero; nobody needs to ask the scorer. Here only changed outputs are scored,
before and after.
"""

from __future__ import annotations

import math
import operator
from collections.abc import Callable, Hashable, Mapping
from dataclasses import dataclass
from typing import Generic, TypeVar

K = TypeVar("K", bound=Hashable)
T = TypeVar("T")


@dataclass(frozen=True)
class ChangedComparison(Generic[K]):
    """``differences`` holds score after minus score before, for the changed outputs only."""

    items: int
    differences: Mapping[K, float]
    scorer_calls: int

    @property
    def changed(self) -> int:
        return len(self.differences)

    @property
    def share_changed(self) -> float | None:
        """The part of all outputs that the step touched, or ``None`` without outputs."""
        return self.changed / self.items if self.items else None

    @property
    def mean_difference(self) -> float | None:
        """The effect on all outputs; unchanged ones count as zero. ``None`` without outputs."""
        return math.fsum(self.differences.values()) / self.items if self.items else None

    @property
    def mean_when_changed(self) -> float | None:
        """The effect where there is one, or ``None`` if nothing changed."""
        return math.fsum(self.differences.values()) / self.changed if self.changed else None

    @property
    def better(self) -> int:
        return sum(difference > 0 for difference in self.differences.values())

    @property
    def worse(self) -> int:
        return sum(difference < 0 for difference in self.differences.values())


def compare_changed(
    before: Mapping[K, T],
    after: Mapping[K, T],
    score: Callable[[K, T], float],
    *,
    same: Callable[[T, T], bool] = operator.eq,
) -> ChangedComparison[K]:
    """Score the outputs that differ between ``before`` and ``after``, each in both versions.

    Both map the same cases to outputs. ``score(case, output)`` is the same scorer for both sides;
    the two scores of a case are asked for one right after the other, in changing order. ``same``
    decides whether an output is unchanged: everything the scorer looks at has to be compared.

    Raises ``ValueError`` if the cases differ or a score is not a finite number. Errors of the
    scorer are passed on.
    """
    if before.keys() != after.keys():
        odd = next(iter(before.keys() ^ after.keys()))
        raise ValueError(f"both sides need the same cases; {odd!r} is only on one")
    differences: dict[K, float] = {}
    calls = 0
    for case, old in before.items():
        new = after[case]
        if same(old, new):
            continue
        if len(differences) % 2:
            late, early = score(case, new), score(case, old)
        else:
            early, late = score(case, old), score(case, new)
        calls += 2
        if not (math.isfinite(early) and math.isfinite(late)):
            raise ValueError(f"the scorer gave {early} and {late} for {case!r}")
        differences[case] = late - early
    return ChangedComparison(len(before), differences, calls)
