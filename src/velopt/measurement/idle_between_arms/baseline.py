"""The usual way: a short pause after each arm, whatever is still going on."""

from __future__ import annotations

import time
from collections.abc import Callable


def pause_between_arms(
    seconds: float = 0.1, *, sleep: Callable[[float], object] = time.sleep
) -> float:
    """Sleep, and hope that it was enough. Returns the seconds."""
    sleep(seconds)
    return seconds
