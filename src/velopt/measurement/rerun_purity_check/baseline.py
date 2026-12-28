"""The usual way: every input once, each in a process of its own."""

from __future__ import annotations

import multiprocessing
from collections.abc import Callable, Hashable, Sequence
from concurrent.futures import ProcessPoolExecutor
from typing import TypeVar

from velopt.measurement.rerun_purity_check.optimized import RerunReport

Item = TypeVar("Item")
R = TypeVar("R")


def check_once(
    function: Callable[[Item], R], inputs: Sequence[Item], *, digest: Callable[[R], Hashable] = repr
) -> RerunReport:
    """One clean run per input. There is nothing to compare a result with.

    ``function`` must be picklable, as the child process imports it.
    """
    context = multiprocessing.get_context("spawn")
    results = []
    for item in inputs:
        with ProcessPoolExecutor(max_workers=1, mp_context=context) as pool:
            results.append(digest(pool.submit(function, item).result(timeout=60)))
    return RerunReport(len(results), tuple(results))
