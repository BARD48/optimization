"""The usual way: every failure is tried once more, whatever it was."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def retry_every_failure(
    call: Callable[[float], T],
    *,
    total: float = 30.0,
    pause: float = 0.1,
    transient: tuple[type[Exception], ...] = (ConnectionError, TimeoutError),
    sleep: Callable[[float], object] = time.sleep,
) -> T:
    """A call that waited to the end of its time limit is sent again and waits once more."""
    try:
        return call(total)
    except transient:
        sleep(pause)
    return call(total)
