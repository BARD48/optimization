"""The usual way: time the run and trust that the machine is what it was a minute ago."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class PlainRun(Generic[T]):
    result: T
    seconds: float


def timed_run(
    function: Callable[[], T], *, clock: Callable[[], float] = time.perf_counter
) -> PlainRun[T]:
    start = clock()
    result = function()
    return PlainRun(result, clock() - start)
