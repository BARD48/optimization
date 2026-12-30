"""Judge whether a figure kept growing during a long run: memory, open files, connections.

The last sample minus the first one depends on where in a cycle the two happened to be, counts the
warm-up as a leak, and calls one late cache fill the same thing as steady growth. Here the warm-up
is cut off, the low level of each stretch of the run is taken, and a line is laid through those
levels that a few odd ones cannot bend. Its uncertainty decides whether there is an answer at all.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import combinations, pairwise

MIN_LEVELS = 6


@dataclass(frozen=True)
class GrowthVerdict:
    """``kind`` is ``flat``, ``growing``, ``step`` or ``undecided``; ``reason`` explains it.

    ``per_hour`` is the growth in the unit of the values, apart from a single step, and ``low`` and
    ``high`` enclose it (about 95 %). ``step`` is the size of a jump that stands out, else ``None``.
    ``levels`` are the (seconds, value) points that were judged.
    """

    kind: str
    reason: str
    per_hour: float | None = None
    low: float | None = None
    high: float | None = None
    step: float | None = None
    levels: tuple[tuple[float, float], ...] = ()


def _levels(
    samples: Sequence[tuple[float, float]],
    idle: Sequence[tuple[float, float]] | None,
    windows: int,
) -> list[tuple[float, float]]:
    """One low level per idle span, or per window of equal length when none are given."""
    first, last = samples[0][0], samples[-1][0]
    if idle is not None:
        spans = [(start, end) for start, end in sorted(idle) if start >= first]
    else:
        width = (last - first) / windows
        spans = [(first + width * n, first + width * (n + 1)) for n in range(windows)]
    levels, at = [], 0
    for start, end in spans:
        while at < len(samples) and samples[at][0] < start:
            at += 1
        inside = []
        while at < len(samples) and (samples[at][0] < end or end >= last):
            inside.append(samples[at][1])
            at += 1
        if inside:
            # While idle everything counts; under load only the low end, where nothing is running.
            level = (
                statistics.median(inside)
                if idle is not None
                else sorted(inside)[(len(inside) - 1) // 10]
            )
            levels.append(((start + end) / 2, level))
    return levels


def _slope(levels: Sequence[tuple[float, float]]) -> tuple[float, float, float]:
    """Theil-Sen: the median of the slopes between all pairs, and an interval around it."""
    slopes = sorted((b[1] - a[1]) / (b[0] - a[0]) for a, b in combinations(levels, 2))
    count, pairs = len(levels), len(slopes)
    spread = 1.96 * math.sqrt(count * (count - 1) * (2 * count + 5) / 18)
    low = max(0, math.floor((pairs - spread) / 2))
    high = min(pairs - 1, math.ceil((pairs + spread) / 2))
    return statistics.median(slopes), slopes[low], slopes[high]


def _single_step(levels: Sequence[tuple[float, float]]) -> tuple[int, float] | None:
    """The one jump upwards that is much larger than every other change between two levels."""
    changes = [later[1] - earlier[1] for earlier, later in pairwise(levels)]
    at = max(range(len(changes)), key=changes.__getitem__)
    others = [change for index, change in enumerate(changes) if index != at]
    if changes[at] <= 3 * max(map(abs, others)):
        return None
    return at, changes[at] - statistics.median(others)


def assess_growth(
    samples: Sequence[tuple[float, float | None]],
    *,
    tolerance_per_hour: float,
    warmup_share: float = 0.1,
    idle: Sequence[tuple[float, float]] | None = None,
    windows: int = 12,
) -> GrowthVerdict:
    """Judge ``samples`` of (seconds, value), oldest first; a value of ``None`` is left out.

    ``tolerance_per_hour`` is the growth you accept, in the unit of the values: decide it before the
    run. The first ``warmup_share`` of the time is not judged. ``idle`` lists (start, end) stretches
    without load, which give the cleanest levels; without it the run is cut into ``windows`` of
    equal length, each of which should be longer than one cycle of the load.
    """
    if tolerance_per_hour < 0:
        raise ValueError("tolerance_per_hour must not be negative")
    if not 0 <= warmup_share < 1:
        raise ValueError("warmup_share must be from 0 up to, not including, 1")
    if windows < MIN_LEVELS:
        raise ValueError(f"windows must be at least {MIN_LEVELS}")
    if any(b[0] < a[0] for a, b in pairwise(samples)):
        raise ValueError("samples must be in the order of time")
    known = [(at, value) for at, value in samples if value is not None]
    if known:
        cut = known[0][0] + warmup_share * (known[-1][0] - known[0][0])
        known = [sample for sample in known if sample[0] >= cut]
    if len(known) < MIN_LEVELS or known[0][0] == known[-1][0]:
        return GrowthVerdict("undecided", f"only {len(known)} samples after the warm-up")
    levels = _levels(known, idle, windows)
    if len(levels) < MIN_LEVELS:
        return GrowthVerdict(
            "undecided", f"{len(levels)} levels, {MIN_LEVELS} are needed", levels=tuple(levels)
        )
    found = _single_step(levels)
    rest = levels
    if found is not None:
        at, size = found
        rest = [(t, value - size if n > at else value) for n, (t, value) in enumerate(levels)]
    per_hour, low, high = (3600 * figure for figure in _slope(rest))
    step = found[1] if found else None
    hours = (levels[-1][0] - levels[0][0]) / 3600
    if per_hour > tolerance_per_hour and low > 0:
        kind, reason = "growing", f"grows by {per_hour:.4g} an hour, {tolerance_per_hour:g} allowed"
    elif high > tolerance_per_hour:
        kind = "undecided"
        reason = f"between {low:.4g} and {high:.4g} an hour: too noisy or too short a run"
    elif step is not None and step > tolerance_per_hour * hours:
        kind, reason = "step", f"rose once by {step:.4g} and stayed level before and after"
    else:
        kind, reason = "flat", f"at most {high:.4g} an hour, {tolerance_per_hour:g} allowed"
    return GrowthVerdict(kind, reason, per_hour, low, high, step, tuple(levels))
