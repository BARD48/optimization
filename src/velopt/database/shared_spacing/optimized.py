"""A minimum distance between calls to one target, kept by all processes together.

A timer inside each process keeps that process polite; five processes are five times too fast.
Here one row per target says when the next call may start. A single statement reads that time,
moves it on by one distance, and returns the slot it has just taken. Nothing is held while the
caller waits, so a process that dies in between costs one unused slot and blocks nobody.
"""

from __future__ import annotations

import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass

_CREATE = """
CREATE TABLE IF NOT EXISTS call_slot (
    target TEXT PRIMARY KEY NOT NULL,
    next_at INTEGER NOT NULL  -- microseconds since 1970
) WITHOUT ROWID"""

# The condition is checked on the stored row under the write lock: if the line is too long, the
# row is left alone and nothing is returned.
_TAKE = """
INSERT INTO call_slot (target, next_at) VALUES (:target, :now + :distance)
ON CONFLICT (target) DO UPDATE SET next_at = max(next_at, :now) + :distance
WHERE next_at - :now <= :longest_wait
RETURNING next_at - :distance"""


@dataclass(frozen=True)
class Slot:
    """The caller may start at ``at`` (seconds since 1970), which is ``wait`` seconds from now."""

    at: float
    wait: float


def create_slots(connection: sqlite3.Connection) -> None:
    """Create the table ``call_slot`` unless it is there. Commits unless a transaction is open."""
    connection.execute(_CREATE)


def claim_slot(
    connection: sqlite3.Connection,
    target: str,
    distance: float,
    *,
    longest_wait: float = 60.0,
    clock: Callable[[], float] = time.time,
) -> Slot | None:
    """Take the next free slot of ``target``; the caller then sleeps ``slot.wait`` seconds.

    Slots of one target are at least ``distance`` seconds apart, whoever asks. ``None`` means
    that the next free slot is more than ``longest_wait`` seconds away: the line is full, and
    nothing was taken. A slot cannot be given back.

    ``clock`` must be the same for all callers, as the time of day is on one machine. The slot is
    committed at once; inside an open transaction the others would have to wait for its end, so
    that raises ``sqlite3.ProgrammingError``. When the write lock is not free within the
    connection's timeout, ``sqlite3.OperationalError`` is raised and nothing was taken.
    """
    if distance <= 0 or longest_wait < 0:
        raise ValueError("distance must be positive and longest_wait not negative")
    if connection.in_transaction:
        raise sqlite3.ProgrammingError("a slot must be committed at once: end the transaction")
    connection.execute("BEGIN IMMEDIATE")
    try:
        # Read behind the lock, so that a wait for the lock is not counted as time before it.
        now = clock()
        rows = connection.execute(
            _TAKE,
            {
                "target": target,
                "now": round(now * 1e6),
                "distance": round(distance * 1e6),
                "longest_wait": round(longest_wait * 1e6),
            },
        ).fetchall()
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    if not rows:
        return None
    at = rows[0][0] / 1e6
    return Slot(at, max(0.0, at - now))
