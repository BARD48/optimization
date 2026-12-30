"""The usual way: the next in the list, each with the same number of attempts."""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from typing import TypeVar

from velopt.reliability.independent_fallback.optimized import Target

T = TypeVar("T")


def call_in_order(
    targets: Sequence[Target],
    send: Callable[[Target], T],
    *,
    unavailable: tuple[type[Exception], ...] = (ConnectionError, TimeoutError),
    tries: int = 3,
    pause: float = 0.5,
    sleep: Callable[[float], object] = time.sleep,
) -> T:
    """Raise the last error when every target has failed."""
    last: Exception | None = None
    for target in targets:
        for attempt in range(tries):
            try:
                return send(target)
            except unavailable as error:
                last = error
                if attempt + 1 < tries:
                    sleep(pause * 2.0**attempt)
    if last is None:
        raise ValueError("at least one target and one attempt")
    raise last
