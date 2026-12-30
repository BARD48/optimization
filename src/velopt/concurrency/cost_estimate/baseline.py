"""The usual way: the size of the input in bytes decides."""

from __future__ import annotations

from collections.abc import Mapping

from velopt.concurrency.cost_estimate.optimized import Estimate


class SizeModel:
    """A job is heavy when its input has more than ``threshold`` bytes."""

    def __init__(self, threshold: float) -> None:
        self._threshold = threshold

    def estimate(self, drivers: Mapping[str, float]) -> Estimate:
        size = drivers["bytes"]
        return Estimate(size, self._threshold, 1.0, (("bytes", size),))

    def learn(self, estimate: Estimate, actual: float) -> None:
        """A size is a size: there is nothing to correct."""
        return
