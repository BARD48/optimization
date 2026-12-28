"""The usual way: if anything is wrong, all of it once more."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from typing import TypeVar

from velopt.documents.resume_on_remainder.optimized import ResumedRun

U = TypeVar("U")
R = TypeVar("R")


def process_again(
    units: Sequence[U],
    process: Callable[[Sequence[U]], Iterable[R]],
    check: Callable[[U, R], bool],
    *,
    max_runs: int = 20,
) -> ResumedRun[R]:
    """The results of the first run in which every one is sound, or none."""
    error: Exception | None = None
    for run in range(1, max_runs + 1):
        try:
            results = list(process(units))
        except Exception as problem:
            error = problem
            continue
        if len(results) == len(units) and all(map(check, units, results)):
            return ResumedRun(dict(enumerate(results)), {}, range(0), run, run * len(units), error)
    return ResumedRun({}, {}, range(len(units)), max_runs, max_runs * len(units), error)
