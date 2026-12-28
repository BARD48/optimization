"""Overload is work that waits, not a processor that is busy.

A processor at 98 % may be doing exactly what it should, and one at 30 % may belong to a machine
where everybody waits for the disk. Two things tell the difference: the share of time in which some
task had to wait for a resource, which Linux publishes in ``/proc/pressure``, and how long
work stands in your own queue compared with its best recent time.
"""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from threading import Lock


@dataclass(frozen=True)
class StallShares:
    """Shares of time, 0 to 1, in the last 10, 60 and 300 seconds; ``total`` is in seconds."""

    last_10: float
    last_60: float
    last_300: float
    total: float


def parse_pressure(text: str) -> dict[str, StallShares]:
    """Read a file of ``/proc/pressure``. ``ValueError`` if it is something else.

    ``some`` is the share of time in which at least one task waited, ``full`` the share in which all
    of them did.
    """
    found = {}
    for line in text.splitlines():
        kind, *pairs = line.split()
        values = dict(pair.split("=", 1) for pair in pairs)
        try:
            shares = [float(values[name]) / 100 for name in ("avg10", "avg60", "avg300")]
            total = int(values["total"]) / 1e6
            found[kind] = StallShares(shares[0], shares[1], shares[2], total=total)
        except KeyError as error:
            raise ValueError(f"no {error} in {line!r}") from None
    if "some" not in found:
        raise ValueError("there is no line 'some'")
    return found


def read_pressure(resource: str, *, root: Path = Path("/proc/pressure")) -> float | None:
    """The share of the last 10 seconds in which something waited for ``cpu``, ``io`` or ``memory``.

    ``None`` where the system does not say: not Linux, an old kernel, or the feature is off.
    """
    try:
        return parse_pressure((root / resource).read_text("ascii"))["some"].last_10
    except (OSError, ValueError):
        return None


@dataclass(frozen=True)
class PressureReading:
    """One look at all signals. ``None`` means "not known" everywhere, and never "zero"."""

    #: 0 is relaxed, 1 or more is pressed: the worst of the known signals, each as a part of its
    #: limit.
    strain: float | None
    #: Whether to act now. True once in each window at most.
    react: bool
    #: The share of time for each resource.
    stalls: Mapping[str, float | None]
    #: By how many seconds even the luckiest entry of the last window waited longer in your queue
    #: than the luckiest one of the best recent window.
    queue: float | None

    @property
    def pressed(self) -> bool | None:
        return None if self.strain is None else self.strain >= 1


class WaitPressure:
    """Combines the waiting that the system reports with the waiting in your own queue.

    It is pressed if some task waited for a resource during ``stalled`` (a share) of the time, or if
    all entries of your queue waited at least ``extra_wait`` seconds longer than in the best of the
    last ``remember`` windows. The shortest wait of a window is used, because a short burst makes
    some entries wait, but only a queue that does not get empty makes all of them wait.

    A signal that is missing takes no part. After a reaction the averages still speak of the time
    before it, so ``react`` is true only once in ``window`` seconds. Thread-safe.
    """

    def __init__(
        self,
        *,
        stalled: float = 0.3,
        extra_wait: float = 0.1,
        window: float = 10.0,
        remember: int = 30,
        resources: Sequence[str] = ("cpu", "io", "memory"),
        read: Callable[[str], float | None] = read_pressure,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not 0 < stalled <= 1 or extra_wait <= 0 or window <= 0 or remember < 2:
            raise ValueError(
                "0 < stalled <= 1, extra_wait > 0, window > 0 and remember >= 2 must hold"
            )
        self._stalled, self._extra_wait, self._window = stalled, extra_wait, window
        self._resources, self._read, self._clock = tuple(resources), read, clock
        self._lock = Lock()
        self._best: deque[float] = deque(maxlen=remember)  # of each window in which work came
        self._began = clock()
        self._shortest: float | None = None
        self._current = False  # whether the newest of them is of the window that has just ended
        self._reacted = float("-inf")

    def waited(self, seconds: float) -> None:
        """Report how long an entry stood in your queue. Report also those that did not wait."""
        with self._lock:
            self._turn_over(self._clock())
            if self._shortest is None or seconds < self._shortest:
                self._shortest = max(0.0, seconds)

    def check(self) -> PressureReading:
        """Look at all signals. ``read`` is called once for each resource."""
        stalls = {resource: self._read(resource) for resource in self._resources}
        with self._lock:
            now = self._clock()
            self._turn_over(now)
            queue = None
            if self._current and len(self._best) > 1:
                queue = self._best[-1] - min(self._best)
            parts = [share / self._stalled for share in stalls.values() if share is not None]
            if queue is not None:
                parts.append(queue / self._extra_wait)
            strain = max(parts) if parts else None
            react = strain is not None and strain >= 1 and now - self._reacted >= self._window
            if react:
                self._reacted = now
        return PressureReading(strain, react, stalls, queue)

    def _turn_over(self, now: float) -> None:
        """Close the window if it is over."""
        passed = now - self._began
        if passed < self._window:
            return
        if self._shortest is not None:
            self._best.append(self._shortest)
        # After a long pause the window that has just ended is an empty one, and says nothing.
        self._current = self._shortest is not None and passed < 2 * self._window
        self._shortest = None
        self._began = now - passed % self._window
