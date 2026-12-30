"""The usual way: the last sample minus the first one."""

from __future__ import annotations

from collections.abc import Sequence


def grew(samples: Sequence[tuple[float, float]], *, tolerance_per_hour: float) -> bool:
    """Whether the end of the run is higher than its beginning by more than is allowed."""
    hours = (samples[-1][0] - samples[0][0]) / 3600
    return samples[-1][1] - samples[0][1] > tolerance_per_hour * hours
