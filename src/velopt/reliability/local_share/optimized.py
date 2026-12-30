"""At most N at once over all instances of a program, also while they cannot ask each other.

Normally every permit is a lease in a shared store, which counts them. A lease ends by itself, so
an instance that dies frees its permits. When the store cannot be reached, each instance goes on
with a fixed part of the limit; the parts add up to the limit. When the store is back, the permits
that are in use are entered first, and only then new ones are given out.
"""

from __future__ import annotations

import contextlib
import os
import sqlite3
import threading
import time
import uuid
from collections.abc import Callable, Collection
from dataclasses import dataclass
from typing import Protocol


class StoreUnavailable(ConnectionError):
    """The shared store did not answer. Says nothing about whether a permit is free."""


class LeaseStore(Protocol):
    """Counts leases by the store's own clock. Every method may raise :class:`StoreUnavailable`."""

    def take(self, name: str, lease: str, limit: int, seconds: float) -> bool:
        """Enter a lease if fewer than ``limit`` are valid."""
        ...

    def renew(self, name: str, lease: str, seconds: float) -> bool:
        """Extend a lease that is still valid."""
        ...

    def enter(self, name: str, leases: Collection[str], seconds: float) -> None:
        """Enter leases that are in use already, whatever the limit."""
        ...

    def drop(self, name: str, lease: str) -> None:
        """Remove a lease. No error if there is none."""
        ...


class SqliteLeases:
    """A store for the processes of one machine. Thread-safe.

    ``now`` is an SQL expression for the present time in seconds. It is evaluated by the store, so
    the clocks of its clients do not matter. A server database has a function of its own for it.
    """

    def __init__(
        self,
        path: str | os.PathLike[str],
        *,
        timeout: float = 1.0,
        now: str = "((julianday('now') - 2440587.5) * 86400.0)",
    ) -> None:
        self._path, self._timeout, self._now = path, timeout, now
        self._lock = threading.Lock()
        self._db: sqlite3.Connection | None = None

    def take(self, name: str, lease: str, limit: int, seconds: float) -> bool:
        return (
            self._write(
                (f"DELETE FROM leases WHERE name = ? AND expires <= {self._now}", (name,)),
                (
                    f"INSERT INTO leases SELECT ?, ?, {self._now} + ?"
                    " WHERE (SELECT count(*) FROM leases WHERE name = ?) < ?",
                    (name, lease, seconds, name, limit),
                ),
            )
            == 1
        )

    def renew(self, name: str, lease: str, seconds: float) -> bool:
        return (
            self._write(
                (
                    f"UPDATE leases SET expires = {self._now} + ?"
                    f" WHERE name = ? AND id = ? AND expires > {self._now}",
                    (seconds, name, lease),
                )
            )
            == 1
        )

    def enter(self, name: str, leases: Collection[str], seconds: float) -> None:
        statement = f"REPLACE INTO leases VALUES (?, ?, {self._now} + ?)"
        self._write(*((statement, (name, lease, seconds)) for lease in leases))

    def drop(self, name: str, lease: str) -> None:
        self._write(("DELETE FROM leases WHERE name = ? AND id = ?", (name, lease)))

    def close(self) -> None:
        """Close the file. The next call opens it again."""
        with self._lock:
            self._disconnect()

    def _write(self, *statements: tuple[str, tuple[object, ...]]) -> int:
        """All statements in one transaction. Returns the rows changed by the last one."""
        with self._lock:
            try:
                db = self._db or self._connect()
                db.execute("BEGIN IMMEDIATE")
                changed = 0
                for statement, values in statements:
                    changed = db.execute(statement, values).rowcount
                db.execute("COMMIT")
                return changed
            except sqlite3.Error as error:
                self._disconnect()  # also rolls back; the next call starts afresh
                raise StoreUnavailable(str(error)) from error

    def _connect(self) -> sqlite3.Connection:
        self._db = db = sqlite3.connect(
            self._path, timeout=self._timeout, isolation_level=None, check_same_thread=False
        )
        # A power failure may cost the last leases, but it ends their holders as well.
        with contextlib.suppress(sqlite3.OperationalError):
            db.execute("PRAGMA journal_mode = WAL")  # may fail while another process does the same
        db.execute("PRAGMA synchronous = NORMAL")
        db.execute(
            "CREATE TABLE IF NOT EXISTS leases (name TEXT NOT NULL, id TEXT NOT NULL,"
            " expires REAL NOT NULL, PRIMARY KEY (name, id)) WITHOUT ROWID"
        )
        return db

    def _disconnect(self) -> None:
        if self._db is not None:
            self._db.close()
            self._db = None


@dataclass(frozen=True, slots=True)
class SharedLease:
    id: str
    #: Given out of this instance's own part, because the store could not be reached.
    local: bool


class SharedLimiter:
    """At most ``limit`` leases of ``name`` at once, over all instances.

    ``instance`` is this instance's number, from 0 to ``instances - 1``. It decides who gets the
    remainder when the limit is divided for the time without a store. After a failure, the store is
    left alone for ``retry_after`` seconds, so that not every call waits for it.

    A holder calls :meth:`renew` more often than every ``lease_seconds`` and stops working when that
    returns ``False``; it calls :meth:`release` at the end. ``clock`` only measures durations in
    this process. Thread-safe; calls to the store are made one at a time.
    """

    def __init__(
        self,
        store: LeaseStore,
        name: str,
        *,
        limit: int,
        instance: int,
        instances: int,
        lease_seconds: float = 30.0,
        retry_after: float = 5.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if limit < 1 or not 0 <= instance < instances:
            raise ValueError("limit must be at least 1 and instance between 0 and instances - 1")
        if lease_seconds <= 0 or retry_after < 0:
            raise ValueError("lease_seconds must be above 0 and retry_after not negative")
        self._store, self._name, self._limit = store, name, limit
        self._share = limit // instances + (instance < limit % instances)
        self._seconds, self._retry_after, self._clock = lease_seconds, retry_after, clock
        self._lock = threading.Lock()
        self._held: dict[str, float] = {}  # lease -> when it ends by our own clock
        self._retry_at: float | None = None  # set while the store is taken for unreachable

    @property
    def share(self) -> int:
        """How many this instance may hold while the store cannot be reached."""
        return self._share

    @property
    def degraded(self) -> bool:
        """Whether the store could not be reached the last time."""
        return self._retry_at is not None

    def acquire(self) -> SharedLease | None:
        """A lease, or ``None`` when the limit is reached. Never waits for a lease."""
        lease = uuid.uuid4().hex
        with self._lock:
            now = self._begin()
            taken = self._ask(
                lambda: self._store.take(self._name, lease, self._limit, self._seconds)
            )
            if taken is None and len(self._held) < self._share:
                self._held[lease] = now + self._seconds
                return SharedLease(lease, local=True)
            if taken:
                self._held[lease] = now + self._seconds
                return SharedLease(lease, local=False)
            return None

    def renew(self, lease: SharedLease) -> bool:
        """Extend a lease. ``False``: it has ended, and somebody else may have the permit."""
        with self._lock:
            now = self._begin()
            if lease.id not in self._held:
                return False
            if self._ask(lambda: self._store.renew(self._name, lease.id, self._seconds)) is False:
                del self._held[lease.id]
                return False
            self._held[lease.id] = now + self._seconds
            return True

    def release(self, lease: SharedLease) -> None:
        """Give a lease back. If the store cannot be told, it finds out when the lease expires."""
        with self._lock:
            self._begin()
            if self._held.pop(lease.id, None) is not None:
                self._ask(lambda: self._store.drop(self._name, lease.id))

    def _begin(self) -> float:
        """Forget leases whose holder has not renewed them, and return the time."""
        now = self._clock()
        for lease in [lease for lease, end in self._held.items() if end <= now]:
            del self._held[lease]
        return now

    def _ask(self, question: Callable[[], bool | None]) -> bool | None:
        """The store's answer, or ``None`` when it cannot be reached."""
        if self._retry_at is not None and self._clock() < self._retry_at:
            return None
        try:
            if self._retry_at is not None:
                # Back again. It must know first what is in use here: leases that we gave out
                # ourselves, and older ones that have expired there while we could not renew them.
                self._store.enter(self._name, list(self._held), self._seconds)
                self._retry_at = None
            return question()
        except StoreUnavailable:
            self._retry_at = self._clock() + self._retry_after
            return None
