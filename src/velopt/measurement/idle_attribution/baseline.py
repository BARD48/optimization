"""The usual way: one total before and after, and a guess about the reason."""

from __future__ import annotations

import time
from collections.abc import Callable


def idle_total(
    total: Callable[[], float],
    *,
    window: float = 60.0,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], object] = time.sleep,
) -> float:
    """What the whole system uses per second while nothing is asked of it."""
    before, start = total(), clock()
    sleep(window)
    return (total() - before) / (clock() - start)
