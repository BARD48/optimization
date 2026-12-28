"""The usual way: look at the clock, call the function once, look at the clock again."""

from __future__ import annotations

import time
from collections.abc import Callable


def measure(function: Callable[[], object]) -> float:
    """Seconds one call took by the system clock, which may move in steps longer than the call."""
    start = time.time()
    function()
    return time.time() - start
