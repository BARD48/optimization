"""The usual way: a thread pool over a Python function. Only one thread computes at a time."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from typing import TypeVar

B = TypeVar("B")
R = TypeVar("R")


def map_batches(
    python: Callable[[B], R], batches: Iterable[B], *, workers: int | None = None
) -> list[R]:
    """Return the answer for each batch, in order."""
    with ThreadPoolExecutor(workers or os.cpu_count()) as pool:
        return list(pool.map(python, batches))
