"""An alert for what did not happen.

An alert on errors needs somebody who reports the error. If the reporter itself is dead, everything
is quiet, and quiet looks like healthy. So the healthy case is made to speak: each job, host or loop
gives a regular sign of life, and the alert goes off when one is overdue.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

_logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class SignEvent:
    """``kind`` is ``"missing"`` or ``"back"``. ``silent`` is the time without a sign, in seconds.

    For a name that never gave a sign it is counted from the moment it was expected.
    """

    name: str
    kind: str
    silent: float

    def __str__(self) -> str:
        if self.kind == "missing":
            return f"{self.name}: no sign of life for {self.silent:.1f} s"
        return f"{self.name}: back after {self.silent:.1f} s"


@dataclass(slots=True)
class _Expected:
    interval: float
    grace: float
    last: float  # the latest sign, or the time since when one is expected
    due: float  # overdue after this
    missing: bool = False


def _log(event: SignEvent) -> None:
    level = logging.ERROR if event.kind == "missing" else logging.INFO
    _logger.log(level, "%s", event)


class ExpectedSigns:
    """Knows who has to give a sign of life, and tells ``alert`` once when one stays away.

    :meth:`sign` is called by, or on behalf of, those who are watched, :meth:`check` regularly by
    the watcher. Run the watcher in another process, better on another machine, than what it
    watches, or both fall silent together.

    ``alert`` is called at the two edges only: when a sign is overdue, and when it comes back. If
    it raises, the edge is not passed and it is called again at the next opportunity, so a
    notification that could not be sent is not lost.

    ``startup_grace`` is added to the first deadline of every name, for the time in which
    everything is still starting. Thread-safe. ``clock`` is monotonic by default; to compare with
    times that others have measured, use the wall clock on both sides.
    """

    def __init__(
        self,
        alert: Callable[[SignEvent], object] = _log,
        *,
        startup_grace: float = 0.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if startup_grace < 0:
            raise ValueError("startup_grace must not be negative")
        self._alert, self._clock = alert, clock
        self._startup_grace = startup_grace
        self._lock = threading.RLock()  # an alert may come back with a question
        self._names: dict[str, _Expected] = {}

    def expect(self, name: str, interval: float, *, grace: float = 0.0) -> None:
        """From now on, expect a sign of ``name`` every ``interval`` seconds.

        It is missing ``interval + grace`` seconds after the latest one. Calling this again
        changes the times and keeps everything else, so repeating it does not hide a silence.
        """
        if interval <= 0 or grace < 0:
            raise ValueError("interval must be positive and grace not negative")
        with self._lock:
            known = self._names.get(name)
            if known is None:
                now = self._clock()
                due = now + interval + grace + self._startup_grace
                self._names[name] = _Expected(interval, grace, now, due)
            else:
                known.due += interval + grace - known.interval - known.grace
                known.interval, known.grace = interval, grace

    def forget(self, name: str) -> None:
        """Expect no more signs of ``name``, without an alert. Harmless for an unknown name."""
        with self._lock:
            self._names.pop(name, None)

    def sign(self, name: str, at: float | None = None) -> bool:
        """Note a sign of life; returns whether it counted.

        ``at`` is when it was given, for signs that travel through a queue or a file. One that is
        older than the latest one, or than the expectation itself, proves nothing and is ignored;
        one from the future counts as given now. Raises ``KeyError`` for an unknown name.
        """
        with self._lock:
            expected, now = self._names[name], self._clock()
            at = now if at is None else min(at, now)
            if at < expected.last:
                return False
            silent = at - expected.last
            due = at + expected.interval + expected.grace
            if expected.missing and now <= due:  # otherwise it is news, but old news
                self._alert(SignEvent(name, "back", silent))
                expected.missing = False
            expected.last, expected.due = at, due
            return True

    def check(self) -> list[SignEvent]:
        """Alert for every name that has become overdue since the last look; returns the events.

        If ``alert`` raises, the other names are still looked at, and then the first error is
        passed on.
        """
        events, problem = [], None
        with self._lock:
            now = self._clock()
            for name, expected in list(self._names.items()):
                if expected.missing or now <= expected.due:
                    continue
                event = SignEvent(name, "missing", now - expected.last)
                try:
                    self._alert(event)
                except Exception as error:
                    problem = problem or error
                    continue
                expected.missing = True
                events.append(event)
        if problem is not None:
            raise problem
        return events

    def missing(self) -> list[str]:
        """The names whose absence has been reported and that are not back."""
        with self._lock:
            return [name for name, expected in self._names.items() if expected.missing]
