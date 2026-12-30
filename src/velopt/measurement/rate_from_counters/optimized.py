"""Turn raw counters of several replicas into one rate.

A counter only grows, until its process restarts and it begins at zero again. So the difference
has to be taken for each replica on its own, before anything is added up.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class RateReading:
    """``per_second`` is ``None`` when no replica had an earlier reading to compare with.

    ``increase`` is what was counted since the last reading of each replica. ``replicas`` of them
    took part, ``new`` ones were seen for the first time and ``resets`` had started again.
    """

    per_second: float | None
    increase: float
    replicas: int
    new: int
    resets: int


class CounterRate:
    """Feed it one reading of all replicas after the other. A replica may be missing at times.

    After ``forget_after`` seconds without a reading a replica counts as new again. Set it to a few
    times the interval between readings.
    """

    def __init__(self, *, forget_after: float = 300.0) -> None:
        if not forget_after > 0:
            raise ValueError("forget_after must be positive")
        self._forget_after = forget_after
        self._last: dict[str, tuple[float, float]] = {}
        self._at = -math.inf

    def update(self, readings: Mapping[str, float], at: float) -> RateReading:
        """``readings`` maps the name of each replica to its counter, read at ``at`` seconds."""
        if not (math.isfinite(at) and at > self._at):
            raise ValueError("the time has to be finite and later than the one before")
        for replica, value in readings.items():
            if not (math.isfinite(value) and value >= 0):
                raise ValueError(f"the counter of {replica!r} is {value}, not a count")
        self._at = at
        oldest = at - self._forget_after
        self._last = {name: last for name, last in self._last.items() if last[0] >= oldest}

        per_second = increase = 0.0
        new = resets = 0
        for replica, value in readings.items():
            last = self._last.get(replica)
            self._last[replica] = (at, value)
            if last is None:
                new += 1
                continue
            start, before = last
            if value < before:
                resets += 1
                before = 0.0  # All that it shows now was counted after the restart.
            increase += value - before
            per_second += (value - before) / (at - start)
        known = len(readings) - new
        return RateReading(per_second if known else None, increase, known, new, resets)
