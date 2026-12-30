"""The usual way: all runs of the first variant, then all runs of the second."""

from __future__ import annotations

import statistics
from collections.abc import Callable, Mapping


def compare(
    variants: Mapping[str, Callable[[], float]], *, rounds: int = 3, warmup: int = 1
) -> dict[str, float]:
    """Each variant's mean cost divided by that of the first one, measured one after the other."""
    means = {}
    for name, run in variants.items():
        for _ in range(warmup):
            run()
        means[name] = statistics.fmean(run() for _ in range(2 * rounds))
    reference = next(iter(means.values()))
    return {name: mean / reference for name, mean in means.items()}
