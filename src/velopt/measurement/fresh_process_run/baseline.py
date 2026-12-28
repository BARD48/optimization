"""The usual way: call the function here, in the process that has run the others."""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping, Sequence
from typing import Any, TypeVar

from velopt.measurement.fresh_process_run.optimized import FreshRun
from velopt.measurement.process_memory import process_memory

R = TypeVar("R")


def run_here(
    function: Callable[..., R], args: Sequence[Any] = (), kwargs: Mapping[str, Any] | None = None
) -> FreshRun[R]:
    """Time and peak of a call. The peak is that of the largest run so far, whichever it was."""
    before = process_memory().peak_rss
    cpu, start = time.process_time(), time.perf_counter()
    value = function(*args, **(kwargs or {}))
    seconds, cpu = time.perf_counter() - start, time.process_time() - cpu
    return FreshRun(value, seconds, cpu, process_memory().peak_rss, before)
