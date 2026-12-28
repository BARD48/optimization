"""Lower the effort of new requests while the process is near its limit.

A request that starts when the process is nearly full is given a cheaper level than it would get
on a quiet day, so that it finishes and leaves room. Running work is never touched: the decision
is an immutable value made once, at the start. Each step down has two marks, one at which it
begins and a lower one at which it ends, so that a load that moves around one value does not
switch the level back and forth.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from threading import Lock
from typing import Generic, TypeVar

L = TypeVar("L")


@dataclass(frozen=True)
class Mark:
    """One step down: begins when the load reaches ``lower_at``, ends below ``raise_below``."""

    lower_at: float
    raise_below: float

    def __post_init__(self) -> None:
        if not (math.isfinite(self.lower_at) and math.isfinite(self.raise_below)):
            raise ValueError("marks must be finite numbers")
        if self.raise_below > self.lower_at:
            raise ValueError("raise_below must not be above lower_at")


@dataclass(frozen=True)
class GivenEffort(Generic[L]):
    """What a request was given. ``reduced_by`` counts levels, ``load`` is what was read."""

    level: L
    requested: L
    reduced_by: int
    load: float


class EffortGovernor(Generic[L]):
    """Levels from the cheapest to the dearest, and one :class:`Mark` for every step down.

    ``load`` reads how near the process is to its limit, in whatever unit the marks use (a share
    of busy slots, a queue length, memory). ``floor`` is the level a reduction never goes below;
    a request that asks for less than the floor gets what it asked for. After a step began, it
    ends no earlier than ``hold`` seconds later. Thread-safe. ``load`` is called outside the lock;
    what it raises reaches the caller, and a reading that is not a number is a ``ValueError``.
    """

    def __init__(
        self,
        levels: Sequence[L],
        marks: Sequence[Mark],
        *,
        load: Callable[[], float],
        floor: L | None = None,
        hold: float = 0.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._levels = list(levels)
        if len(self._levels) < 2 or len(set(self._levels)) != len(self._levels):
            raise ValueError("at least two different levels, the cheapest first")
        self._marks = tuple(marks)
        if not self._marks:
            raise ValueError("at least one mark")
        for before, after in zip(self._marks, self._marks[1:], strict=False):
            if after.lower_at < before.lower_at or after.raise_below < before.raise_below:
                raise ValueError("marks must rise from one step to the next")
        if floor is not None and floor not in self._levels:
            raise ValueError(f"floor {floor!r} is not a level")
        if not 0 <= hold < math.inf:
            raise ValueError("hold must be 0 or more seconds")
        self._floor = 0 if floor is None else self._levels.index(floor)
        self._load = load
        self._hold = hold
        self._clock = clock
        self._lock = Lock()
        self._steps = 0
        self._since: list[float] = [0.0] * len(self._marks)

    @property
    def steps(self) -> int:
        """How many levels new requests are lowered by at the moment."""
        return self._steps

    def choose(self, requested: L, *, explicit: bool = False) -> GivenEffort[L]:
        """The level for a request that starts now.

        ``explicit=True`` says that the caller chose ``requested`` on purpose: it is kept.
        """
        try:
            wanted = self._levels.index(requested)
        except ValueError:
            raise ValueError(f"{requested!r} is not a level") from None
        load = float(self._load())
        if math.isnan(load):
            raise ValueError("the load reading is not a number")
        with self._lock:
            steps = self._update(load)
        given = wanted
        if not explicit:
            given = max(wanted - steps, min(wanted, self._floor))
        return GivenEffort(self._levels[given], requested, wanted - given, load)

    def _update(self, load: float) -> int:
        now = self._clock()
        while self._steps < len(self._marks) and load >= self._marks[self._steps].lower_at:
            self._since[self._steps] = now
            self._steps += 1
        while self._steps:
            last = self._steps - 1
            mark = self._marks[last]
            # A load that still reaches lower_at keeps the step, also when both marks are equal.
            if load >= mark.raise_below or load >= mark.lower_at:
                break
            if now - self._since[last] < self._hold:
                break
            self._steps = last
        return self._steps
