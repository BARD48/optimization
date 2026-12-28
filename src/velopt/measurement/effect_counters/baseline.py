"""The usual way: time the run and believe it."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import TypeVar

R = TypeVar("R")


def timed(run: Callable[[], R]) -> tuple[R, float]:
    """The result and the seconds it took, whether or not the work was done."""
    start = time.perf_counter()
    result = run()
    return result, time.perf_counter() - start
