"""Notice a search that comes back short although there was more to find.

An approximate index picks its candidates first and filters them afterwards. If the filter is
strict, ten results are asked for and three come back, without any error. Three may also be all
there are. An exact count tells the two apart, but costs what the index was meant to save, so only
some of the short searches are counted exactly, and never further than the number asked for.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class UnderfillReport:
    """Figures since the counter was made.

    ``short`` searches returned fewer than asked. Of these ``checked`` were counted exactly:
    ``underfilled`` had left out matches, ``missing`` altogether, and the others were complete.
    ``failed_checks`` raised, and ``skipped_checks`` were due but over the limit.
    """

    searches: int
    short: int
    checked: int
    underfilled: int
    missing: int
    failed_checks: int
    skipped_checks: int

    @property
    def underfilled_estimate(self) -> float | None:
        """How many of all short searches were underfilled, judging by the checked ones.

        ``None`` when there were short searches and none of them has been checked.
        """
        if not self.short:
            return 0.0
        return self.short * self.underfilled / self.checked if self.checked else None


class UnderfillCounter:
    """Watches searches without touching their results. Safe for threads.

    The first short search is checked, and then each ``sample``-th one, but no more than
    ``max_checks`` in ``per_seconds``. ``clock`` counts seconds and must not go backwards.
    """

    def __init__(
        self,
        *,
        sample: int = 10,
        max_checks: int = 10,
        per_seconds: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if sample < 1 or max_checks < 1 or not per_seconds > 0:
            raise ValueError("sample and max_checks must be 1 or more, per_seconds above 0")
        self._sample, self._max_checks, self._per_seconds = sample, max_checks, per_seconds
        self._clock, self._lock = clock, threading.Lock()
        self._searches = self._short = self._checked = self._underfilled = 0
        self._missing = self._failed = self._skipped = 0
        self._period, self._in_period = clock(), 0

    def due(self, asked: int, returned: int) -> bool:
        """Count one search. ``True`` if it should be checked: then call :meth:`checked`."""
        with self._lock:
            self._searches += 1
            if returned >= asked:
                return False
            self._short += 1
            if (self._short - 1) % self._sample:
                return False
            now = self._clock()
            if now - self._period >= self._per_seconds:
                self._period, self._in_period = now, 0
            if self._in_period >= self._max_checks:
                self._skipped += 1
                return False
            self._in_period += 1
            return True

    def checked(self, asked: int, returned: int, matches: int | None) -> None:
        """The outcome of a check: how many matches exist, or ``None`` if it failed."""
        with self._lock:
            if matches is None:
                self._failed += 1
                return
            self._checked += 1
            left_out = min(asked, matches) - returned
            if left_out > 0:
                self._underfilled += 1
                self._missing += left_out

    def record(self, asked: int, returned: int, count_matches: Callable[[int], int]) -> None:
        """Count one search, and check it if it is due.

        ``count_matches(limit)`` counts the matches exactly, by a scan with the same filter, and
        may stop at ``limit``. An exception of it is counted and does not reach the caller.
        """
        if not self.due(asked, returned):
            return
        try:
            matches: int | None = count_matches(asked)
        except Exception:
            matches = None
        self.checked(asked, returned, matches)

    def report(self) -> UnderfillReport:
        with self._lock:
            return UnderfillReport(
                searches=self._searches,
                short=self._short,
                checked=self._checked,
                underfilled=self._underfilled,
                missing=self._missing,
                failed_checks=self._failed,
                skipped_checks=self._skipped,
            )
