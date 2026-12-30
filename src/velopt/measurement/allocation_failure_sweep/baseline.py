"""The usual way: one test of the happy path, and one in which the first step fails."""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

from velopt.measurement.allocation_failure_sweep.optimized import FailingStep

R = TypeVar("R")


def two_tests(function: Callable[[FailingStep], R]) -> list[str]:
    """What the two tests find. The later steps never fail, and nobody looks for leaks."""
    expected = function(FailingStep(None, MemoryError))
    try:
        result = function(FailingStep(1, MemoryError))
    except Exception as error:
        return [f"step 1: {type(error).__name__}"]
    return [] if result == expected else ["step 1: wrong result"]
