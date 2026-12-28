"""The usual way: one workload, with as many repeats as whoever wrote it thought of."""

from __future__ import annotations

from velopt.measurement.repeat_share_sweep.optimized import Arm, repeat_trace


def one_workload(
    without: Arm, with_cache: Arm, *, share: float = 0.5, count: int = 200, seed: int = 0
) -> float:
    """The cost with the cache divided by the cost without it, at a single share of repeats."""
    trace = repeat_trace(count, share, seed=seed)
    return with_cache(trace) / without(trace)
