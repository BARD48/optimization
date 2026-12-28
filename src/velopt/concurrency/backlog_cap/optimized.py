"""A queue in SQLite that refuses an item at the door when too many wait already.

A limit on running work says nothing about the line in front of it. One class can fill it without
end, and its items then expire while they wait. Here the number of waiting items is limited per
class and altogether, and the check and the enqueue are one transaction, so that several processes
agree. Items that were taken, cancelled or have expired leave the count.
"""

from __future__ import annotations

import math
import sqlite3
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from threading import Lock


@dataclass(frozen=True)
class Offer:
    """``ahead`` is the number that waited before this one: of its class, or altogether if the
    total limit refused it. ``refused_by`` is ``class`` or ``total``, ``id`` set if accepted."""

    accepted: bool
    ahead: int
    id: int | None = None
    refused_by: str | None = None


@dataclass(frozen=True)
class Waiting:
    id: int
    work_class: str
    payload: str


class BacklogCap:
    """``per_class`` names the classes and how many of each may wait; ``total`` limits them all.

    ``clock`` is the wall clock, which processes share. Open one instance per process;
    it may be used by several threads.
    """

    def __init__(
        self,
        path: str | Path,
        *,
        per_class: Mapping[str, int],
        total: int,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if not per_class or min(per_class.values()) < 0 or total < 0:
            raise ValueError("limits must be 0 or more, for at least one class")
        self._limits = dict(per_class)
        self._total = total
        self._clock = clock
        self._lock = Lock()
        self._db = sqlite3.connect(path, timeout=10, isolation_level=None, check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=NORMAL")
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS waiting (id INTEGER PRIMARY KEY AUTOINCREMENT,"
            " class TEXT NOT NULL, payload TEXT NOT NULL, expires REAL)"
        )
        self._db.execute("CREATE INDEX IF NOT EXISTS waiting_class ON waiting (class, id)")
        self._db.execute("CREATE INDEX IF NOT EXISTS waiting_end ON waiting (expires)")

    def offer(self, work_class: str, payload: str, *, ttl: float | None = None) -> Offer:
        """Enqueue if there is room. ``ttl`` seconds after that a waiting item expires."""
        if work_class not in self._limits:
            raise ValueError(f"unknown class {work_class!r}")
        if ttl is not None and not 0 < ttl < math.inf:
            raise ValueError("ttl must be a positive number of seconds")
        with self._transaction() as now:
            of_class = self._count(work_class)
            if of_class >= self._limits[work_class]:
                return Offer(False, of_class, refused_by="class")
            everything = self._count(None)
            if everything >= self._total:
                return Offer(False, everything, refused_by="total")
            made = self._db.execute(
                "INSERT INTO waiting (class, payload, expires) VALUES (?, ?, ?)",
                (work_class, payload, None if ttl is None else now + ttl),
            )
            return Offer(True, of_class, made.lastrowid)

    def take(self, work_class: str | None = None) -> Waiting | None:
        """Remove and return the oldest waiting item, of one class or of any."""
        where, values = ("WHERE class = ?", (work_class,)) if work_class else ("", ())
        with self._transaction():
            row = self._db.execute(
                f"SELECT id, class, payload FROM waiting {where} ORDER BY id LIMIT 1", values
            ).fetchone()
            if row is None:
                return None
            self._db.execute("DELETE FROM waiting WHERE id = ?", (row[0],))
            return Waiting(*row)

    def cancel(self, item_id: int) -> bool:
        """Remove a waiting item. ``False`` if it no longer waits."""
        with self._transaction():
            return self._db.execute("DELETE FROM waiting WHERE id = ?", (item_id,)).rowcount == 1

    def waiting(self, work_class: str | None = None) -> int:
        with self._transaction():
            return self._count(work_class)

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def _count(self, work_class: str | None) -> int:
        if work_class is None:
            return self._db.execute("SELECT COUNT(*) FROM waiting").fetchone()[0]
        query = "SELECT COUNT(*) FROM waiting WHERE class = ?"
        return self._db.execute(query, (work_class,)).fetchone()[0]

    @contextmanager
    def _transaction(self) -> Iterator[float]:
        """One writer at a time, with what has expired removed first."""
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                now = self._clock()
                self._db.execute("DELETE FROM waiting WHERE expires <= ?", (now,))
                yield now
                self._db.execute("COMMIT")
            except BaseException:
                self._db.execute("ROLLBACK")
                raise
