"""Compare two rankings without calling another order of equal scores a difference.

A rewritten query returns the same rows, and where scores are equal it returns them in another
order. Both orders are right. Comparing the lists reports a bug that is none; comparing the sets
misses real ones. Here rows with equal scores form a group, and the groups are compared: the same
members at the same ranks. A limit may cut the last group anywhere, so of that one only a part has
to be there.
"""

from __future__ import annotations

import math
from collections.abc import Hashable, Sequence
from dataclasses import dataclass
from itertools import pairwise

Row = tuple[Hashable, float]


@dataclass(frozen=True)
class RankingMatch:
    """True if the rankings say the same. Otherwise ``reason`` explains the first difference.

    ``rank`` counts from 1. ``unproven`` lists rows at the cut whose score fits, but which the
    expected ranking does not show, because it was cut at the same place.
    """

    same: bool
    reason: str = ""
    rank: int | None = None
    unproven: tuple[Hashable, ...] = ()

    def __bool__(self) -> bool:
        return self.same


def _checked(rows: Sequence[Row], side: str) -> dict[Hashable, float]:
    scores: dict[Hashable, float] = {}
    for key, score in rows:
        if key in scores:
            raise ValueError(f"{key!r} is twice in the {side} ranking")
        if not math.isfinite(score):
            raise ValueError(f"{key!r} has a score that is not a finite number")
        scores[key] = score
    return scores


def _groups(rows: Sequence[Row], tolerance: float) -> list[tuple[int, int]]:
    """Where runs of equal scores begin and end. Raises if the scores go up and down."""
    steps = [later[1] - earlier[1] for earlier, later in pairwise(rows)]
    if any(step > tolerance for step in steps) and any(step < -tolerance for step in steps):
        raise ValueError("the expected ranking is not in the order of its scores")
    ends = [n for n, step in enumerate(steps, 1) if abs(step) > tolerance]
    return list(pairwise([0, *ends, len(rows)])) if rows else []


def same_ranking(
    expected: Sequence[Row],
    actual: Sequence[Row],
    *,
    limit: int | None = None,
    tolerance: float = 0.0,
) -> RankingMatch:
    """Compare rows of (id, score), best first, in rising or falling order of the scores.

    Neighbouring scores that differ by at most ``tolerance`` belong to one group, and the scores of
    a row may differ by as much between the two sides. ``limit`` says that ``actual`` holds only
    the first rows. Then give more rows as ``expected``, at least to the end of the group at the
    cut: members of that group are checked against it. If ``expected`` was cut by the same limit,
    rows it cannot know are accepted by their score and listed as ``unproven``.

    Raises ``ValueError`` for an id that occurs twice, for scores that are not finite, for an
    ``expected`` ranking out of order, and for a negative limit or tolerance.
    """
    if tolerance < 0 or (limit is not None and limit < 0):
        raise ValueError("limit and tolerance must not be negative")
    known = _checked(expected, "expected")
    _checked(actual, "actual")
    groups = _groups(expected, tolerance)
    size = len(expected) if limit is None else min(limit, len(expected))
    if len(actual) != size:
        return RankingMatch(False, f"{len(actual)} rows instead of {size}")
    cut_here = limit is not None and len(expected) == limit
    unproven = []
    for start, end in groups:
        members = dict(expected[start:end])
        low, high = min(members.values()) - tolerance, max(members.values()) + tolerance
        for rank, (key, score) in enumerate(actual[start : min(end, size)], start + 1):
            if key in members:
                if abs(score - members[key]) > tolerance:
                    reason = f"rank {rank}: {key!r} has score {score:g} instead of {members[key]:g}"
                    return RankingMatch(False, reason, rank)
            elif key not in known and cut_here and end == len(expected) and low <= score <= high:
                unproven.append(key)
            else:
                where = f"ranks {start + 1} to {end}" if end - start > 1 else f"rank {rank}"
                missing = next(k for k in members if k not in dict(actual[start:end]))
                reason = f"rank {rank}: {key!r} is not among {where}; {missing!r} is expected there"
                return RankingMatch(False, reason, rank)
    return RankingMatch(True, unproven=tuple(unproven))
