"""The usual way: every request gets what it asks for, however busy the process is."""

from __future__ import annotations

from typing import Generic, TypeVar

from velopt.concurrency.load_dependent_effort.optimized import GivenEffort

L = TypeVar("L")


class FixedEffort(Generic[L]):
    """Same call as the governor, no reading of the load."""

    def choose(self, requested: L, *, explicit: bool = False) -> GivenEffort[L]:
        return GivenEffort(requested, requested, 0, 0.0)
