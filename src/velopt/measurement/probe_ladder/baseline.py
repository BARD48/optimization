"""The usual way: time each probe many times, one kind after the other, and subtract."""

from __future__ import annotations

import statistics
import time
from collections.abc import Callable, Sequence

from velopt.measurement.probe_ladder.optimized import Rung


async def probe_in_blocks(
    rungs: Sequence[Rung], *, rounds: int, clock: Callable[[], float] = time.perf_counter
) -> dict[str, float]:
    """All calls of one rung, then all of the next: what drifts meanwhile lands on one step.

    The result has the median time to the first output of each rung, less that of the one before.
    """
    steps: dict[str, float] = {}
    before = 0.0
    for rung in rungs:
        firsts = []
        for _ in range(rounds):
            marked: list[float] = []

            def first_output(marked: list[float] = marked) -> None:
                marked.append(clock())

            began = clock()
            await rung.probe(first_output)
            firsts.append((marked[0] if marked else clock()) - began)
        median = statistics.median(firsts)
        steps[rung.name], before = median - before, median
    return steps
