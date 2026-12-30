"""A restarted worker takes back at once what it held in its former life.

A lease protects a job while its worker is silent: it might only be slow. The worker itself knows
better. When it starts again under the same name, its former life is over, and waiting for the end
of that lease protects nobody. So every start gets a higher incarnation number, and with it the
jobs of all lower ones become free, while the leases of other workers stay untouched.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from types import TracebackType
from typing import Any

_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS owned_workers (name TEXT PRIMARY KEY, incarnation INTEGER NOT NULL)"
    " WITHOUT ROWID",
    "CREATE TABLE IF NOT EXISTS owned_jobs (id INTEGER PRIMARY KEY AUTOINCREMENT,"
    " payload TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'ready', worker TEXT, incarnation INTEGER,"
    " lease_until REAL, attempts INTEGER NOT NULL DEFAULT 0, result TEXT)",
    "CREATE INDEX IF NOT EXISTS owned_next ON owned_jobs (state, id)",
)


class Superseded(Exception):
    """A newer process with this worker's name has started. This one must stop."""


class NotHeld(Exception):
    """The job is not lent to this worker any more, or is over. Drop the work."""


@dataclass(frozen=True)
class WorkerIdentity:
    """One life of a worker. The number grows with every start; a clock is not involved."""

    name: str
    incarnation: int


@dataclass(frozen=True)
class OwnedJob:
    """A job on loan. ``worker`` and ``attempts`` together are the token of this loan."""

    id: int
    payload: Any
    worker: WorkerIdentity
    attempts: int  #: how often the job was lent, this time included


class OwnedJobs:
    """A job queue in one SQLite file whose workers have names that survive a restart.

    A name belongs to one running process: take something that the same worker has after a restart
    and that no other has at the same time, such as the number of its place in a group of replicas.
    If two processes use one name at once, the one that started later wins. The jobs of the other
    are given away and each of its calls raises :class:`Superseded`, so nothing is stored twice.

    Every loan counts as an attempt, whatever ended it. A job whose ``max_attempts`` are used up is
    not lent again and ends as ``failed``.

    Threads can share one object. ``clock`` is the wall clock, since processes compare its times.
    """

    def __init__(
        self,
        path: str | os.PathLike[str],
        *,
        lease: float = 60.0,
        max_attempts: int = 3,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if lease <= 0 or max_attempts < 1:
            raise ValueError("lease must be positive and max_attempts at least 1")
        self.lease = lease
        self.max_attempts = max_attempts
        self._clock = clock
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, timeout=30, isolation_level=None, check_same_thread=False)
        try:
            with self._transaction() as db:
                for statement in _SCHEMA:
                    db.execute(statement)
        except BaseException:
            self._db.close()
            raise

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                yield self._db
                self._db.execute("COMMIT")
            except BaseException:
                if self._db.in_transaction:
                    self._db.execute("ROLLBACK")
                raise

    def put(self, payload: Any) -> int:
        """Store a job (JSON) and return its id."""
        body = json.dumps(payload)
        with self._transaction() as db:
            number = db.execute("INSERT INTO owned_jobs (payload) VALUES (?)", (body,)).lastrowid
        assert number is not None
        return number

    def start(self, name: str) -> tuple[WorkerIdentity, int]:
        """Begin a new life of the worker ``name``, once per start of its process.

        Returns the identity to work with and how many jobs of former lives were taken back.
        """
        if not name:
            raise ValueError("a worker needs a name")
        with self._transaction() as db:
            (number,) = db.execute(
                "INSERT INTO owned_workers VALUES (?, 1) ON CONFLICT (name)"
                " DO UPDATE SET incarnation = incarnation + 1 RETURNING incarnation",
                (name,),
            ).fetchone()
            freed = self._free(db, "worker = ? AND incarnation < ?", (name, number))
        return WorkerIdentity(name, number), freed

    def take(self, worker: WorkerIdentity) -> OwnedJob | None:
        """Borrow the oldest free job for ``lease`` seconds, or return ``None``."""
        now = self._clock()
        with self._transaction() as db:
            self._check(db, worker)
            self._free(db, "lease_until <= ?", (now,))
            row = db.execute(
                "UPDATE owned_jobs SET state = 'running', worker = ?, incarnation = ?,"
                " lease_until = ?, attempts = attempts + 1 WHERE id ="
                " (SELECT id FROM owned_jobs WHERE state = 'ready' ORDER BY id LIMIT 1)"
                " RETURNING id, payload, attempts",
                (worker.name, worker.incarnation, now + self.lease),
            ).fetchone()
        return None if row is None else OwnedJob(row[0], json.loads(row[1]), worker, row[2])

    def heartbeat(self, job: OwnedJob) -> None:
        """Extend the loan to ``lease`` seconds from now."""
        self._change(job, "lease_until = ?", (self._clock() + self.lease,))

    def finish(self, job: OwnedJob, result: Any = None) -> None:
        """Store the result. Raises :class:`Superseded` or :class:`NotHeld` if the loan is over."""
        self._change(job, "state = 'done', lease_until = NULL, result = ?", (json.dumps(result),))

    def give_back(self, job: OwnedJob) -> None:
        """Return a job unfinished, after an error or before an orderly stop."""
        with self._transaction() as db:
            self._check(db, job.worker, job)
            self._free(db, "id = ?", (job.id,))

    def state(self, job_id: int) -> tuple[str, int, Any]:
        """``ready``, ``running``, ``done`` or ``failed``; the attempts; the result."""
        with self._lock:
            row = self._db.execute(
                "SELECT state, attempts, result FROM owned_jobs WHERE id = ?", (job_id,)
            ).fetchone()
        if row is None:
            raise KeyError(job_id)
        return row[0], row[1], None if row[2] is None else json.loads(row[2])

    def _free(self, db: sqlite3.Connection, which: str, values: tuple[object, ...]) -> int:
        """End loans. The attempt stays counted, so a job that kills its worker does not go on."""
        return db.execute(
            "UPDATE owned_jobs SET worker = NULL, incarnation = NULL, lease_until = NULL,"
            " state = CASE WHEN attempts >= ? THEN 'failed' ELSE 'ready' END"
            f" WHERE state = 'running' AND {which}",
            (self.max_attempts, *values),
        ).rowcount

    @staticmethod
    def _check(db: sqlite3.Connection, worker: WorkerIdentity, job: OwnedJob | None = None) -> None:
        row = db.execute(
            "SELECT incarnation FROM owned_workers WHERE name = ?", (worker.name,)
        ).fetchone()
        if row is None or row[0] != worker.incarnation:
            raise Superseded(f"{worker.name} has started again; life {worker.incarnation} is over")
        if job is not None:
            held = db.execute(
                "SELECT 1 FROM owned_jobs WHERE id = ? AND state = 'running' AND worker = ?"
                " AND incarnation = ? AND attempts = ?",
                (job.id, worker.name, worker.incarnation, job.attempts),
            ).fetchone()
            if held is None:
                raise NotHeld(f"job {job.id} is not lent to {worker.name} any more")

    def _change(self, job: OwnedJob, changes: str, values: tuple[object, ...]) -> None:
        with self._transaction() as db:
            self._check(db, job.worker, job)
            db.execute(f"UPDATE owned_jobs SET {changes} WHERE id = ?", (*values, job.id))

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def __enter__(self) -> OwnedJobs:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.close()
