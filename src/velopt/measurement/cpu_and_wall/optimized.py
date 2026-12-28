"""Time a call by the wall clock and by CPU, over enough loops for both clocks to mean something.

The wall clock says how long the caller waited; CPU time says how much work was done. A call that
sleeps has the first and not the second. The CPU clock of some systems moves in steps of about
16 ms, so a figure is only reported when it is well above the step.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Timing:
    """Seconds for one call. ``cpu`` is ``None`` when the CPU clock is too coarse to tell."""

    wall: float
    cpu: float | None
    loops: int

    @property
    def busy(self) -> float | None:
        """CPU per wall second: about 1 is computing, about 0 is waiting, above 1 is threads."""
        return None if self.cpu is None or self.wall == 0 else self.cpu / self.wall


def cpu_clock_step() -> float:
    """The smallest step the process CPU clock makes, observed and not believed."""
    claimed = time.get_clock_info("process_time").resolution
    start = time.process_time()
    deadline = time.perf_counter() + 0.1
    while time.perf_counter() < deadline:
        now = time.process_time()
        if now != start:
            return max(claimed, min(now - start, 0.1))
    return max(claimed, 0.1)


def loops_for(function: Callable[[], object], target_seconds: float, limit: int = 1 << 20) -> int:
    """How many calls make one sample of about ``target_seconds``."""
    if target_seconds <= 0:
        raise ValueError("target_seconds must be positive")
    loops = 1
    while True:
        start = time.perf_counter()
        for _ in range(loops):
            function()
        taken = time.perf_counter() - start
        if taken >= target_seconds / 2 or loops >= limit:
            return max(1, min(limit, round(loops * target_seconds / max(taken, 1e-9))))
        loops = min(limit, loops * 4)


def measure(
    function: Callable[[], object], *, loops: int = 1, step: float | None = None, steps: int = 5
) -> Timing:
    """Run ``function`` ``loops`` times; an exception it raises is the caller's to see."""
    if loops < 1:
        raise ValueError("loops must be at least 1")
    step = cpu_clock_step() if step is None else step
    cpu_start, wall_start = time.process_time(), time.perf_counter()
    for _ in range(loops):
        function()
    wall = time.perf_counter() - wall_start
    cpu = time.process_time() - cpu_start
    # Waiting is a finding of its own: a long sample with almost no CPU is reported as such.
    meaningful = cpu >= steps * step or wall >= 4 * steps * step
    return Timing(wall=wall / loops, cpu=cpu / loops if meaningful else None, loops=loops)
