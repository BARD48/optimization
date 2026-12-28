"""A job queue in one SQLite file that survives the death of its workers.

Taking a job does not remove it; it lends the job for a limited time. A worker that dies simply
stops renewing, and the job is given to another one. The loan has a token, so a worker that was only
slow, and comes back when its job belongs to somebody else, is refused.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from types import TracebackType
from typing import Any

_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    payload TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'ready',
    run_at REAL NOT NULL,
    token TEXT,
    lease_until REAL,
    failures INTEGER NOT NULL DEFAULT 0,
    stalls INTEGER NOT NULL DEFAULT 0,
    result TEXT,
    error TEXT,
    ended_at REAL
);
CREATE INDEX IF NOT EXISTS jobs_next ON jobs (state, run_at, id);
"""


def _write_ahead(db: sqlite3.Connection) -> None:
    """Let commits append to a log: one flush to the disk each instead of several.

    Two processes that switch a new file at the same moment get "busy" at once, without the usual
    waiting, so the waiting is done here.
    """
    deadline = time.monotonic() + 30
    while True:
        try:
            db.execute("PRAGMA journal_mode = WAL")
            return
        except sqlite3.OperationalError as error:
            busy = error.sqlite_errorcode & 0xFF == sqlite3.SQLITE_BUSY
            if not busy or time.monotonic() >= deadline:
                raise
        time.sleep(0.01)


class LeaseLost(Exception):
    """The job belongs to another worker now, or is over. Drop the work; do not report it."""


@dataclass(frozen=True)
class Job:
    """A job on loan. ``token`` proves that the loan is still the current one."""

    id: int
    payload: Any
    token: str
    failures: int
    stalls: int


@dataclass(frozen=True)
class JobStatus:
    """``state`` is ``ready``, ``running``, ``done`` or ``failed``."""

    state: str
    failures: int
    stalls: int
    result: Any
    error: str | None


class JobStore:
    """Jobs with JSON payloads, shared by any number of threads and processes of one machine.

    A job runs at least once: a worker can die after its work and before :meth:`finish`. Make the
    effects of a job repeatable.

    Reported failures and stalls (a loan that ran out) are counted apart, because they mean
    different things: ``max_failures`` limits work that does not succeed, ``max_stalls`` work that
    takes its worker down. After a failure the job rests for ``backoff`` seconds, twice as long
    each time, at most ``max_backoff``.

    ``clock`` is the wall clock, since times must mean the same in every process and after a
    restart. If it jumps, jobs come back too early or too late; the token still allows only one
    worker to finish.
    """

    def __init__(
        self,
        path: str | os.PathLike[str],
        *,
        lease: float = 60.0,
        max_failures: int = 5,
        max_stalls: int = 3,
        backoff: float = 2.0,
        max_backoff: float = 600.0,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if lease <= 0 or max_failures < 1 or max_stalls < 1:
            raise ValueError("lease must be positive, max_failures and max_stalls at least 1")
        if not 0 <= backoff <= max_backoff:
            raise ValueError("backoff must be between 0 and max_backoff")
        self.lease = lease
        self.max_failures = max_failures
        self.max_stalls = max_stalls
        self.backoff = backoff
        self.max_backoff = max_backoff
        self._clock = clock
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, timeout=30, isolation_level=None, check_same_thread=False)
        try:
            _write_ahead(self._db)
            with self._transaction() as db:
                for statement in _SCHEMA.split(";"):
                    db.execute(statement)
        except BaseException:
            self._db.close()
            raise

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        """Everything inside happens or nothing does; the write lock is taken at the start."""
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                yield self._db
                self._db.execute("COMMIT")
            except BaseException:
                if self._db.in_transaction:
                    self._db.execute("ROLLBACK")
                raise

    def put(self, payload: Any, *, delay: float = 0.0) -> int:
        """Store a job and return its id. When this returns, the job is on the disk."""
        body = json.dumps(payload)
        with self._transaction() as db:
            row = db.execute(
                "INSERT INTO jobs (payload, run_at) VALUES (?, ?)", (body, self._clock() + delay)
            )
            assert row.lastrowid is not None
            return row.lastrowid

    def take(self) -> Job | None:
        """Borrow the job that is due longest, or ``None``. Loans that ran out end here."""
        now, token = self._clock(), uuid.uuid4().hex
        with self._transaction() as db:
            db.execute(
                "UPDATE jobs SET stalls = stalls + 1, token = NULL, lease_until = NULL,"
                " state = CASE WHEN stalls + 1 >= :most THEN 'failed' ELSE 'ready' END,"
                " ended_at = CASE WHEN stalls + 1 >= :most THEN :now END,"
                " error = 'the worker stopped answering', run_at = :now"
                " WHERE state = 'running' AND lease_until <= :now",
                {"most": self.max_stalls, "now": now},
            )
            row = db.execute(
                "SELECT id, payload, failures, stalls FROM jobs"
                " WHERE state = 'ready' AND run_at <= ? ORDER BY run_at, id LIMIT 1",
                (now,),
            ).fetchone()
            if row is None:
                return None
            db.execute(
                "UPDATE jobs SET state = 'running', token = ?, lease_until = ? WHERE id = ?",
                (token, now + self.lease, row[0]),
            )
        return Job(row[0], json.loads(row[1]), token, row[2], row[3])

    def _settle(self, job: Job, changes: str, values: tuple[object, ...]) -> None:
        with self._transaction() as db:
            changed = db.execute(
                f"UPDATE jobs SET {changes} WHERE id = ? AND token = ?",
                (*values, job.id, job.token),
            )
            if changed.rowcount == 0:
                raise LeaseLost(f"job {job.id} is not yours any more")

    def heartbeat(self, job: Job) -> None:
        """Extend the loan by ``lease`` seconds from now. Call it well before the loan ends."""
        self._settle(job, "lease_until = ?", (self._clock() + self.lease,))

    def finish(self, job: Job, result: Any = None) -> None:
        """Store the result. Raises :class:`LeaseLost` if the job was given to somebody else."""
        self._settle(
            job,
            "state = 'done', token = NULL, lease_until = NULL, error = NULL, result = ?,"
            " ended_at = ?",
            (json.dumps(result), self._clock()),
        )

    def fail(self, job: Job, error: str, *, permanent: bool = False) -> None:
        """Report a failure: the job rests and is tried again, or not if it is ``permanent``."""
        now, failures = self._clock(), job.failures + 1
        over = permanent or failures >= self.max_failures
        rest = min(self.max_backoff, self.backoff * 2.0 ** min(failures - 1, 60))
        self._settle(
            job,
            "state = ?, token = NULL, lease_until = NULL, failures = ?, error = ?, run_at = ?,"
            " ended_at = ?",
            ("failed" if over else "ready", failures, error, now + rest, now if over else None),
        )

    def status(self, job_id: int) -> JobStatus:
        """Raises ``KeyError`` for an id that is unknown or was purged."""
        with self._lock:
            row = self._db.execute(
                "SELECT state, failures, stalls, result, error FROM jobs WHERE id = ?", (job_id,)
            ).fetchone()
        if row is None:
            raise KeyError(job_id)
        state, failures, stalls, result, error = row
        result = None if result is None else json.loads(result)
        return JobStatus(state, failures, stalls, result, error)

    def purge(self, older_than: float) -> int:
        """Delete jobs that ended more than ``older_than`` seconds ago; returns how many."""
        with self._transaction() as db:
            return db.execute(
                "DELETE FROM jobs WHERE ended_at < ?", (self._clock() - older_than,)
            ).rowcount

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def __enter__(self) -> JobStore:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.close()
