"""The usual way: a loop with a fixed pause that repeats whatever went wrong."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def retry(
    function: Callable[[], T],
    *,
    attempts: int = 4,
    pause: float = 0.5,
    sleep: Callable[[float], object] = time.sleep,
) -> T:
    for attempt in range(1, attempts + 1):
        try:
            return function()
        except Exception:
            if attempt == attempts:
                raise
            sleep(pause)
    raise ValueError("attempts must be at least 1")
