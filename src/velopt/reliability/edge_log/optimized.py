"""One line when something breaks, a summary now and then, one line when it works again.

A dependency that is down is noticed by every request. Logging each of them buries everything else
and says nothing new. This reporter speaks at the edges, and in between it says how often the bad
state was met since it last spoke, so that no report is lost from the count.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

_logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class EdgeEvent:
    """What there is to say about one key."""

    key: str
    kind: str  #: ``"degraded"``, ``"still degraded"`` or ``"recovered"``
    count: int  #: reports since this bad phase began
    new: int  #: how many of them no earlier event has counted
    seconds: float  #: since the phase began
    detail: str = ""  #: what the latest report said

    def __str__(self) -> str:
        text = f"{self.key}: {self.kind}"
        if self.kind != "degraded":
            text += f" after {self.seconds:.1f} s, {self.count} reports ({self.new} new)"
        return f"{text}: {self.detail}" if self.detail else text


@dataclass(slots=True)
class _Phase:
    began: float
    spoke: float
    count: int = 0
    told: int = 0
    detail: str = ""


def _log(event: EdgeEvent) -> None:
    level = logging.INFO if event.kind == "recovered" else logging.WARNING
    _logger.log(level, "%s", event)


class EdgeReporter:
    """Turns many reports about a state into few events.

    While a key is degraded, a summary is given at every ``every``-th report, and at the first
    report that comes ``interval`` seconds after the last event; ``None`` switches either off.
    Events of all keys together: the sum of ``new`` is the number of reports, once each phase has
    ended or ``flush`` was called.

    Thread-safe. ``emit`` is called one event at a time, in order, by the thread whose report caused
    it, so it should be quick. An exception it raises reaches that thread.
    """

    def __init__(
        self,
        emit: Callable[[EdgeEvent], object] = _log,
        *,
        every: int | None = 1000,
        interval: float | None = 60.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if every is not None and every < 1:
            raise ValueError("every must be at least 1, or None")
        if interval is not None and interval <= 0:
            raise ValueError("interval must be above 0, or None")
        self._emit, self._clock = emit, clock
        self._every, self._interval = every, interval
        # Re-entrant, because an ``emit`` that logs elsewhere may come back with a report.
        self._lock = threading.RLock()
        self._phases: dict[str, _Phase] = {}

    def degraded(self, key: str, detail: str = "") -> bool:
        """Report the bad state. Returns whether this report caused an event."""
        with self._lock:
            now = self._clock()
            phase = self._phases.get(key)
            first = phase is None
            if phase is None:
                phase = self._phases[key] = _Phase(now, now)
            phase.count += 1
            phase.detail = detail
            due = (
                first
                or (self._every is not None and phase.count - phase.told >= self._every)
                or (self._interval is not None and now - phase.spoke >= self._interval)
            )
            if due:
                self._speak(key, phase, "degraded" if first else "still degraded", now)
            return due

    def recovered(self, key: str) -> bool:
        """Report the good state. Cheap enough for every success; returns whether it was news."""
        if key not in self._phases:
            return False
        with self._lock:
            phase = self._phases.pop(key, None)
            if phase is None:
                return False
            self._speak(key, phase, "recovered", self._clock())
            return True

    def flush(self) -> None:
        """Give a summary of every report not counted yet, for instance before the process ends."""
        with self._lock:
            now = self._clock()
            for key, phase in list(self._phases.items()):
                if phase.count > phase.told:
                    self._speak(key, phase, "still degraded", now)

    def _speak(self, key: str, phase: _Phase, kind: str, now: float) -> None:
        event = EdgeEvent(
            key, kind, phase.count, phase.count - phase.told, now - phase.began, phase.detail
        )
        phase.told, phase.spoke = phase.count, now
        self._emit(event)
