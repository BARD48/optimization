"""Time a known piece of work before and after each run, to notice when the machine changes.

A laptop that gets warm, a neighbour on the same host or another power plan changes the speed of
everything, and a benchmark takes that for a property of the code. A piece of work that never
changes shows it: if it takes longer after the run than before, the run was not measured on one
machine but on two.
"""

from __future__ import annotations

import hashlib
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

T = TypeVar("T")

#: Change it together with ``fixed_work``: times of different versions are not comparable.
WORK_VERSION = 1
_ANSWER = "8f23b417"


def fixed_work() -> None:
    """A few milliseconds of what Python code mostly does: calls, integers, dicts, strings, bytes.

    Raises ``RuntimeError`` if its result is not the known one, because then other work was timed.
    """
    counts: dict[int, int] = {}
    value = 1
    for _ in range(2_000):
        value = (value * 1_103_515_245 + 12_345) % 2_147_483_648
        counts[value % 509] = counts.get(value % 509, 0) + 1
    text = ",".join(f"{key}:{counts[key]}" for key in sorted(counts))
    digest = hashlib.sha256(text.encode() * 60).hexdigest()
    if digest[:8] != _ANSWER:
        raise RuntimeError(f"the reference work gave {digest[:8]} instead of {_ANSWER}")


@dataclass(frozen=True)
class ReferencedRun(Generic[T]):
    """A run and the reference work around it. Store all of it, not only ``seconds``."""

    result: T
    seconds: float
    before: float  #: seconds of the reference work right before the run
    after: float  #: and right after it
    max_drift: float
    version: int  #: of the reference work

    @property
    def drift(self) -> float:
        """How much slower the slower of the two was; 0.1 is 10 percent."""
        return max(self.before, self.after) / min(self.before, self.after) - 1

    @property
    def valid(self) -> bool:
        """``False`` if the machine changed during the run. Then repeat it."""
        return self.drift <= self.max_drift

    @property
    def relative(self) -> float:
        """The run's time in units of the reference work, for a look across machines."""
        return self.seconds / ((self.before + self.after) / 2)


def comparable(first: ReferencedRun[Any], second: ReferencedRun[Any]) -> bool:
    """Whether both runs are valid and the machine was as fast for the one as for the other.

    The smaller of the two bounds counts. Runs with other reference work are never comparable.
    """
    if first.version != second.version or not (first.valid and second.valid):
        return False
    times = (first.before, first.after, second.before, second.after)
    return max(times) / min(times) - 1 <= min(first.max_drift, second.max_drift)


class ReferenceWork:
    """Runs functions with the reference work around them.

    ``max_drift`` is the difference between before and after that is still accepted. The work is
    done ``repeats`` times on each side and the fastest counts, because interruptions only ever
    make it slower. ``work`` and ``version`` replace :func:`fixed_work` by something closer to your
    own load; give changed work another version. Holds no state between runs.
    """

    def __init__(
        self,
        *,
        max_drift: float = 0.1,
        repeats: int = 5,
        work: Callable[[], object] = fixed_work,
        version: int = WORK_VERSION,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        if not max_drift > 0 or repeats < 1:
            raise ValueError("max_drift must be above 0 and repeats at least 1")
        self._max_drift, self._repeats = max_drift, repeats
        self._work, self._version, self._clock = work, version, clock

    def seconds(self) -> float:
        """The time of the reference work now: the fastest of ``repeats``."""
        times = []
        for _ in range(self._repeats):
            start = self._clock()
            self._work()
            times.append(self._clock() - start)
        fastest = min(times)
        if not fastest > 0:
            raise RuntimeError("the clock is too coarse for this reference work")
        return fastest

    def run(self, function: Callable[[], T]) -> ReferencedRun[T]:
        """Time ``function()``. The reference work is not part of ``seconds``.

        An error of ``function`` is passed on, and there is no measurement.
        """
        before = self.seconds()
        start = self._clock()
        result = function()
        seconds = self._clock() - start
        after = self.seconds()
        return ReferencedRun(result, seconds, before, after, self._max_drift, self._version)
