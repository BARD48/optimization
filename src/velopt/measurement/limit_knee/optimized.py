"""Choose a memory limit by what it costs, not by whether anything was killed.

Below a certain limit a program does not die, it gets slow: the kernel drops file pages and reads
them again a moment later. "Nothing was killed" and "95 % in use" look the same on both sides of
that point. Here the same work runs under several limits. For each one the pages that had to be
read again, the time lost waiting for memory and the bytes swapped are divided by the operations
done. Above the knee these costs do not change any more, whatever the limit.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from statistics import median


@dataclass(frozen=True)
class LimitSample:
    """One run under ``limit`` bytes; the other figures are increases during the run.

    ``refaults`` are pages read again after they had been dropped, ``stalled`` the seconds in which
    work waited for memory, ``swapped`` the bytes moved to or from swap. Zero ``operations`` means
    that nothing got done, or that the program was killed.
    """

    limit: int
    operations: int
    refaults: float = 0.0
    stalled: float = 0.0
    swapped: float = 0.0


@dataclass(frozen=True)
class LimitCost:
    """The medians per operation of all samples with one limit."""

    limit: int
    refaults: float
    stalled: float
    swapped: float


@dataclass(frozen=True)
class Knee:
    """``limit`` is the smallest one tested that is as good as the largest, or ``None``.

    ``too_small`` is the largest limit that was not good enough, so the true knee lies between the
    two. ``costs`` lists what was compared, smallest limit first.
    """

    limit: int | None
    too_small: int | None
    costs: tuple[LimitCost, ...]
    reason: str


def _costs(samples: Iterable[LimitSample]) -> list[LimitCost]:
    by_limit: dict[int, list[tuple[float, float, float]]] = {}
    for sample in samples:
        figures = (sample.refaults, sample.stalled, sample.swapped)
        valid = sample.limit > 0 and sample.operations >= 0
        if not valid or not all(0 <= figure < math.inf for figure in figures):
            raise ValueError(f"not a possible sample: {sample}")
        done = sample.operations
        each = [figure / done if done else math.inf for figure in figures]
        by_limit.setdefault(sample.limit, []).append((each[0], each[1], each[2]))
    return [
        LimitCost(limit, *(median(column) for column in zip(*by_limit[limit], strict=True)))
        for limit in sorted(by_limit)
    ]


def find_knee(
    samples: Iterable[LimitSample],
    *,
    refaults: float = 1.0,
    stalled: float = 0.0005,
    swapped: float = 4096.0,
    min_limits: int = 4,
) -> Knee:
    """Find the smallest limit whose costs per operation stay near those of the largest limit.

    ``refaults``, ``stalled`` (seconds) and ``swapped`` (bytes) say how much *more* per operation
    than at the largest limit is accepted. Every larger limit has to pass as well, so a lucky run
    below the knee is not taken for it. Several samples of a limit are merged by their median.

    There is no answer (``limit`` is ``None``) with fewer than ``min_limits`` limits, when the two
    largest still differ, and when all limits are alike, because the knee is then outside of the
    tested range. Raises ``ValueError`` for impossible samples.
    """
    if min_limits < 3 or min(refaults, stalled, swapped) < 0:
        raise ValueError("min_limits must be at least 3, accepted costs not negative")
    costs = _costs(samples)
    if len(costs) < min_limits:
        return Knee(None, None, tuple(costs), f"{len(costs)} limits, {min_limits} are needed")
    best = costs[-1]

    def good(cost: LimitCost) -> bool:
        return (
            cost.refaults <= best.refaults + refaults
            and cost.stalled <= best.stalled + stalled
            and cost.swapped <= best.swapped + swapped
        )

    if math.isinf(best.refaults):
        return Knee(None, best.limit, tuple(costs), "nothing got done at the largest limit")
    short = [index for index, cost in enumerate(costs) if not good(cost)]
    if not short:
        reason = "all limits cost the same: the knee is below the smallest or above the largest"
        return Knee(None, None, tuple(costs), reason)
    last = short[-1]
    if last == len(costs) - 2:
        reason = "costs still fall up to the largest limit: test larger ones"
        return Knee(None, costs[last].limit, tuple(costs), reason)
    return Knee(costs[last + 1].limit, costs[last].limit, tuple(costs), "")
