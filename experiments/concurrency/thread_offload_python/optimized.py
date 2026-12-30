"""Map a function over items with a pool of threads."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from typing import TypeVar

T = TypeVar("T")
R = TypeVar("R")


def map_in_threads(function: Callable[[T], R], items: Iterable[T], *, workers: int = 4) -> list[R]:
    """Return ``[function(item) for item in items]``, computed by up to ``workers`` threads.

    The items are divided into a few runs for each thread, because handing over single small items
    costs more than computing them. The order of the results is that of the items. The first error,
    in the order of the items, is raised after the runs that have begun have ended; runs that have
    not begun are dropped. ``function`` must be safe to call from several threads.
    """
    if workers < 1:
        raise ValueError("workers must be at least 1")
    items = list(items)
    if not items:
        return []
    size = max(1, -(-len(items) // (workers * 4)))
    runs = [items[start : start + size] for start in range(0, len(items), size)]
    with ThreadPoolExecutor(min(workers, len(runs))) as pool:
        futures = [pool.submit(lambda run: [function(item) for item in run], run) for run in runs]
        try:
            return [result for future in futures for result in future.result()]
        except BaseException:
            pool.shutdown(wait=False, cancel_futures=True)
            raise
