"""Scheduled work that runs once for each scheduled time, however many processes offer to do it.

Time is divided into slots that follow from the period alone, not from when the last run happened
to end, so nothing drifts. Processes ask as often as they like; one row in a shared SQLite file
decides who gets a slot. After a pause, only the latest slot is run, not all that were missed.
"""

from __future__ import annotations

import math
import os
import sqlite3
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SlotClaim:
    """The right, and the duty, to do one run."""

    job: str
    slot: int  #: the scheduled time; use it instead of the clock to decide what the run covers
    missed: int  #: slots since the last run that nobody ran
    period: int
    offset: int
    token: str


def slot_at(now: float, period: int, offset: int = 0) -> int:
    """The latest scheduled time that is not after ``now``. The next one is ``period`` later."""
    if period < 1:
        raise ValueError("period must be at least 1 second")
    return (math.floor(now) - offset) // period * period + offset


class SlotClaimer:
    """Hands out slots from one SQLite file that all processes of a machine share.

    ``lease`` is how long a run may take, in seconds, before it is taken for dead; longer runs call
    :meth:`renew`. ``clock`` gives seconds since the epoch.

    If the clock is set back, no slot is run again: nothing is due until the time of the last slot
    has passed. Only when that lies more than ``max_ahead`` seconds in the future, the stored time
    is taken for the mistake of a clock that was wrong then, and is ignored.

    Safe to use from any number of threads and processes. Every call opens the file for itself, so
    there is nothing to close.
    """

    def __init__(
        self,
        path: str | os.PathLike[str],
        *,
        lease: float = 3600.0,
        max_ahead: float = 86_400.0,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if lease <= 0 or max_ahead <= 0:
            raise ValueError("lease and max_ahead must be above 0")
        self._path, self._lease, self._max_ahead, self._clock = path, lease, max_ahead, clock
        with self._exclusive() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS schedule_slots ("
                " job TEXT PRIMARY KEY, ran INTEGER NOT NULL, settled INTEGER NOT NULL,"
                " token TEXT, lease_until REAL NOT NULL) WITHOUT ROWID"
            )

    def claim(self, job: str, period: int, *, offset: int = 0) -> SlotClaim | None:
        """The current slot of ``job``, if it is still free; otherwise ``None``.

        ``None`` also while an earlier run is going on. Slots that begin during a run are skipped,
        see :meth:`finish`. A job that was never run is due at once.
        """
        now = self._clock()
        slot = slot_at(now, period, offset)
        # Most questions find nothing to do. They are answered without taking the write lock.
        with self._open() as db:
            if not self._is_free(self._row(db, job), slot, now):
                return None
        with self._exclusive() as db:
            row = self._row(db, job)
            if not self._is_free(row, slot, now):
                return None  # somebody was quicker
            missed = max(0, (slot - row[0]) // period - 1) if row else 0
            claim = SlotClaim(job, slot, missed, period, offset, uuid.uuid4().hex)
            db.execute(
                "REPLACE INTO schedule_slots VALUES (?, ?, ?, ?, ?)",
                (job, slot, slot, claim.token, now + self._lease),
            )
        return claim

    def renew(self, claim: SlotClaim) -> bool:
        """Extend the lease of a long run. ``False``: it was taken for dead, another may run."""
        with self._exclusive() as db:
            changed = db.execute(
                "UPDATE schedule_slots SET lease_until = ? WHERE job = ? AND token = ?",
                (self._clock() + self._lease, claim.job, claim.token),
            ).rowcount
        return changed == 1

    def finish(self, claim: SlotClaim) -> bool:
        """End a run, also after an error. Slots that began while it ran will not be run.

        Returns ``False`` if the run had lost its lease and another one took its place.
        """
        begun = slot_at(self._clock(), claim.period, claim.offset)
        with self._exclusive() as db:
            changed = db.execute(
                "UPDATE schedule_slots SET token = NULL, settled = max(settled, ?)"
                " WHERE job = ? AND token = ?",
                (begun, claim.job, claim.token),
            ).rowcount
        return changed == 1

    @staticmethod
    def _row(db: sqlite3.Connection, job: str) -> tuple[int, int, str | None, float] | None:
        row: tuple[int, int, str | None, float] | None = db.execute(
            "SELECT ran, settled, token, lease_until FROM schedule_slots WHERE job = ?", (job,)
        ).fetchone()
        return row

    def _is_free(
        self, row: tuple[int, int, str | None, float] | None, slot: int, now: float
    ) -> bool:
        if row is None:
            return True
        _, settled, running, lease_until = row
        if running and now < lease_until <= now + self._lease + self._max_ahead:
            return False
        return not slot <= settled <= slot + self._max_ahead

    @contextmanager
    def _open(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self._path, timeout=30, isolation_level=None)
        try:
            yield db
        finally:
            db.close()  # rolls back what was not committed

    @contextmanager
    def _exclusive(self) -> Iterator[sqlite3.Connection]:
        """A transaction that holds the write lock from its first statement on."""
        with self._open() as db:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.execute("COMMIT")
