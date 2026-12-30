"""Find the lines that allocate memory, and keep apart what stays and what was only passing.

``sys.getsizeof`` measures one object and not what it refers to, and it cannot see memory that was
already given back. The allocation tracer of Python knows both: this module runs a call between two
of its snapshots, reads the difference per source line, and leaves the tracer as it found it.
"""

from __future__ import annotations

import gc
import threading
import tracemalloc
from collections.abc import Callable
from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")

# The tracer is one switch for the whole process: a second report must not turn it off under the
# first one. Re-entrant, so that a traced function may itself ask for a report.
_ONE_AT_A_TIME = threading.RLock()
_OWN = (tracemalloc.Filter(False, tracemalloc.__file__), tracemalloc.Filter(False, __file__))


@dataclass(frozen=True)
class AllocationSite:
    """A source line and what was allocated there and is still held after the call."""

    file: str
    line: int
    size: int
    blocks: int


@dataclass(frozen=True)
class AllocationReport(Generic[T]):
    """``retained``: bytes held after the call, its result included, minus what it gave back.

    ``peak``: the most that was held at one moment of the call.
    """

    result: T
    retained: int
    peak: int
    sites: tuple[AllocationSite, ...]

    def by_file(self) -> dict[str, int]:
        """Bytes still held per file, over the listed sites, largest first."""
        sums: dict[str, int] = {}
        for site in self.sites:
            sums[site.file] = sums.get(site.file, 0) + site.size
        return dict(sorted(sums.items(), key=lambda item: -item[1]))


def allocation_report(function: Callable[[], T], *, top: int = 10) -> AllocationReport[T]:
    """Run ``function`` once and report its allocations, the ``top`` largest lines first.

    Garbage in reference cycles is collected before both readings, so it does not count as held.
    An exception of ``function`` passes through; the tracer is put back to its former state then
    too. Reports of several threads wait for one another, but allocations that *other* code makes
    meanwhile are counted: the tracer sees the whole process.
    """
    if top < 1:
        raise ValueError("top must be at least 1")
    with _ONE_AT_A_TIME:
        ours = not tracemalloc.is_tracing()
        if ours:
            tracemalloc.start()
        try:
            gc.collect()
            first = tracemalloc.take_snapshot()
            held = tracemalloc.get_traced_memory()[0]
            tracemalloc.reset_peak()
            result = function()
            peak = tracemalloc.get_traced_memory()[1] - held
            gc.collect()
            last = tracemalloc.take_snapshot()
        finally:
            if ours:
                tracemalloc.stop()
        # Filtering allocates too, so it waits until both snapshots are taken; and it stays under
        # the lock, so that another thread's report does not see it.
        before, after = first.filter_traces(_OWN), last.filter_traces(_OWN)
        changes = after.compare_to(before, "lineno")
        del first, last, before, after
    grown = sorted((c for c in changes if c.size_diff > 0), key=lambda c: -c.size_diff)
    sites = tuple(
        AllocationSite(
            change.traceback[0].filename,
            change.traceback[0].lineno,
            change.size_diff,
            change.count_diff,
        )
        for change in grown[:top]
    )
    retained = max(0, sum(change.size_diff for change in changes))
    return AllocationReport(result, retained, max(peak, retained), sites)
