"""The usual way: timers around the functions that somebody suspects."""

from __future__ import annotations

import functools
import time
from collections.abc import Callable
from typing import ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")


class SuspectTimers:
    """Adds up the wall time of the functions it was asked to wrap, and of no others."""

    def __init__(self) -> None:
        self.seconds: dict[str, float] = {}

    def timed(self, function: Callable[P, R]) -> Callable[P, R]:
        name = function.__qualname__
        self.seconds[name] = 0.0

        @functools.wraps(function)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            start = time.perf_counter()
            try:
                return function(*args, **kwargs)
            finally:
                self.seconds[name] += time.perf_counter() - start

        return wrapper
