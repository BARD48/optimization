"""The usual way: throw away the runs in which the machine drifted, and divide what is left."""

from __future__ import annotations

from collections.abc import Sequence
from statistics import median


def ratio_without_drifted(
    reference: Sequence[tuple[float, float]],
    candidate: Sequence[tuple[float, float]],
    *,
    tolerance: float = 0.05,
    min_runs: int = 3,
) -> float | None:
    """Each run is ``(measure, speed)``. Keep those near the usual speed, compare the medians.

    ``None`` if fewer than ``min_runs`` of either variant are left.
    """
    if not reference or not candidate:
        raise ValueError("both variants need runs")
    usual = median(speed for _, speed in (*reference, *candidate))
    kept = [
        [measure for measure, speed in arm if abs(speed / usual - 1) <= tolerance]
        for arm in (reference, candidate)
    ]
    if min(map(len, kept)) < min_runs:
        return None
    return median(kept[1]) / median(kept[0])
