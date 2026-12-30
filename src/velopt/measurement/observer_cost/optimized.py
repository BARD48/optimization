"""Measure the measuring: how much a timer, a logger or a tracer adds to the code it watches.

An instrumented run shows the code *and* the instrument, and nobody can see the seam. So the same
work is timed with and without it, in turns, and a call that does nothing is timed in the same way,
to know what the timing itself adds. What is left are two figures: the code, and its observer.
"""

from __future__ import annotations

import statistics
import time
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class ObserverCost:
    """Seconds for one call. ``plain`` is the work alone, ``cost`` what the instrument adds.

    ``probe`` is what this measurement adds to every call; it has been taken off ``plain`` and
    cancels in ``cost``. ``clear`` says whether the instrumented run was slower in every pair.
    """

    plain: float
    cost: float
    probe: float
    clear: bool

    @property
    def share(self) -> float | None:
        """The added part relative to the work; ``None`` when the work is too small to tell."""
        return self.cost / self.plain if self.plain > 0 else None


def _nothing() -> None:
    return


def measure_observer(
    plain: Callable[[], object],
    observed: Callable[[], object],
    *,
    rounds: int = 7,
    sample_seconds: float = 0.005,
    clock: Callable[[], float] = time.perf_counter,
) -> ObserverCost:
    """Compare ``plain`` with ``observed``, the same work with the instrument switched on.

    Both must be repeatable. Every sample repeats its call for about ``sample_seconds``. An
    exception of either passes through.
    """
    if rounds < 3 or sample_seconds <= 0:
        raise ValueError("at least 3 rounds and a positive sample length are needed")

    def sample(function: Callable[[], object], loops: int) -> float:
        start = clock()
        for _ in range(loops):
            function()
        return clock() - start

    loops = 1
    while (taken := sample(observed, loops)) < sample_seconds / 2 and loops < 1 << 22:
        loops *= 2 if taken > sample_seconds / 16 else 8

    times: dict[Callable[[], object], list[float]] = {plain: [], observed: [], _nothing: []}
    if len(times) < 3:
        raise ValueError("plain and observed must be two different functions")
    order = list(times)
    for _ in range(rounds):
        for function in (*order, *reversed(order)):
            times[function].append(sample(function, loops) / loops)
    added = [b - a for a, b in zip(times[plain], times[observed], strict=True)]
    probe = statistics.median(times[_nothing])
    return ObserverCost(
        plain=statistics.median(times[plain]) - probe,
        cost=statistics.median(added),
        probe=probe,
        clear=min(added) > 0,
    )
