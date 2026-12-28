"""The usual way: time the instrumented code and take the result for the code."""

from __future__ import annotations

import time
from collections.abc import Callable


def measure(
    observed: Callable[[], object],
    *,
    loops: int = 100,
    clock: Callable[[], float] = time.perf_counter,
) -> float:
    """Seconds for one call, with everything that happens to be switched on."""
    start = clock()
    for _ in range(loops):
        observed()
    return (clock() - start) / loops
