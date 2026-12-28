"""Try an index or a definition change on the real data, then throw it away.

PostgreSQL can roll back almost any change of definitions. So the change is made inside a
transaction, plans and counters are read there, and the transaction is rolled back: nobody else
ever sees the change, and no copy of the data is needed. The price is that the locks the change
takes are held until the rollback. A watcher on a second session ends the trial as soon as anybody
waits for it.
"""

from __future__ import annotations

import re
import threading
import time
import warnings
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

import psycopg
from psycopg.pq import TransactionStatus

R = TypeVar("R")

#: Modes under which other sessions cannot write (the first two also stop reading or vacuum).
_BLOCKING = ("AccessExclusiveLock", "ExclusiveLock", "ShareRowExclusiveLock", "ShareLock")

_NOISE = re.compile(
    r"'(?:[^']|'')*'"  # string
    r'|"(?:[^"]|"")*"'  # quoted name
    r"|\$([A-Za-z_]\w*|)\$.*?\$\1\$"  # dollar quoted body
    r"|--[^\n]*|/\*.*?\*/",
    re.S,
)
_REFUSED = (
    (r"\bCONCURRENTLY\b", "a concurrent index build or drop commits on its way"),
    (r"^(VACUUM|CLUSTER)\b", "it cannot run inside a transaction"),
    (r"^(CREATE|DROP) (DATABASE|TABLESPACE|SUBSCRIPTION)\b", "it cannot be rolled back"),
    (r"^ALTER (SYSTEM|SUBSCRIPTION)\b", "it cannot be rolled back"),
    (r"^(BEGIN|START|COMMIT|END|ROLLBACK|ABORT|SAVEPOINT|RELEASE|PREPARE TRANSACTION)\b",
     "the trial controls the transaction itself"),
    (r"^DISCARD ALL\b", "it cannot run inside a transaction"),
)  # fmt: skip


class TrialRefused(ValueError):
    """A statement cannot be part of a change that must be rolled back. Nothing was run."""


class TrialAbandoned(Exception):
    """The trial was given up and rolled back: a lock was not free, or others waited on it."""


class TrialCommitted(Exception):
    """The callback ended the trial's transaction. Check what is in the database now."""


class LocksHeldWarning(UserWarning):
    """The trial held a lock that stops writers of an existing table while it ran."""


@dataclass(frozen=True)
class Trial(Generic[R]):
    """What ``inspect`` returned, and which table locks the change and the inspection took."""

    result: R
    seconds: float
    locks: tuple[tuple[str, str], ...]


def check_statement(statement: str) -> None:
    """Raise :class:`TrialRefused` if ``statement`` cannot be rolled back with the rest."""
    bare = _NOISE.sub(" ", statement)
    for part in bare.split(";"):
        words = " ".join(part.split()).upper()
        for pattern, reason in _REFUSED:
            if re.search(pattern, words):
                raise TrialRefused(f"{words[:60]!r}: {reason}")


def trial_change(
    connect: Callable[[], psycopg.Connection[Any]],
    change: Sequence[str],
    inspect: Callable[[psycopg.Connection[Any]], R],
    *,
    lock_timeout: float = 0.2,
    statement_timeout: float = 30.0,
    check_every: float = 0.05,
) -> Trial[R]:
    """Run ``change``, call ``inspect`` on the same session, and roll everything back.

    ``connect`` opens a new connection; two are opened, one for the trial and one that watches, and
    both are closed (a third is opened for the final check if the watcher failed). ``inspect`` must
    only read and must not end the transaction. ``change`` may not contain statements that cannot
    be rolled back. A trial whose watcher failed is given up too.

    A lock that is not free within ``lock_timeout`` seconds gives up the trial. So does any session
    that waits for a lock the trial holds: its running statement is cancelled, and if it is in your
    code at that moment its connection is ended. Both raise :class:`TrialAbandoned`.

    **Locks are held until the rollback.** A plain ``CREATE INDEX`` stops all writes to the table
    for as long as it builds. What is not undone: sequence values, and whatever a function does
    outside the database. Nothing is committed; this is checked with the server's own record of the
    transaction, and :class:`TrialCommitted` is raised otherwise.
    """
    if lock_timeout <= 0 or statement_timeout <= 0 or check_every <= 0:
        raise ValueError("lock_timeout, statement_timeout and check_every must be positive")
    if isinstance(change, str):
        change = [change]
    for statement in change:
        check_statement(statement)
    with connect() as watcher, connect() as session:
        watcher.autocommit = True
        session.autocommit = True
        pid = session.info.backend_pid
        stop = threading.Event()
        waited: list[int] = []
        blind: list[Exception] = []

        def watch() -> None:
            try:
                look()
            except psycopg.Error as error:
                blind.append(error)  # nobody watches any more, so the result is not trusted

        def look() -> None:
            while not stop.wait(check_every):
                row = watcher.execute(
                    "SELECT count(*) FROM pg_stat_activity WHERE %s = ANY(pg_blocking_pids(pid))",
                    (pid,),
                ).fetchone()
                if row and row[0]:
                    waited.append(row[0])
                    watcher.execute(
                        "SELECT CASE WHEN state = 'active' THEN pg_cancel_backend(pid)"
                        " ELSE pg_terminate_backend(pid) END"
                        " FROM pg_stat_activity WHERE pid = %s",
                        (pid,),
                    )

        watching = threading.Thread(target=watch, name="trial-watcher")
        started = time.monotonic()
        xid = None
        try:
            with session.transaction(force_rollback=True):
                session.execute(
                    "SELECT set_config('lock_timeout', %s, true),"
                    " set_config('statement_timeout', %s, true)",
                    (f"{int(lock_timeout * 1000)}ms", f"{int(statement_timeout * 1000)}ms"),
                )
                row = session.execute("SELECT pg_current_xact_id()::text").fetchone()
                xid = row[0] if row else None
                watching.start()
                try:
                    for statement in change:
                        session.execute(statement)  # type: ignore[arg-type]
                    result = inspect(session)
                    if session.info.transaction_status == TransactionStatus.IDLE:
                        raise TrialCommitted("inspect ended the transaction")
                    locks = session.execute(
                        "SELECT relation::int8, relation::regclass::text, mode FROM pg_locks"
                        " WHERE pid = pg_backend_pid() AND locktype = 'relation'"
                        " AND relation >= 16384 ORDER BY 2, 3"
                    ).fetchall()
                finally:
                    stop.set()
                    watching.join()
                if blind:
                    raise TrialAbandoned("the watching session failed") from blind[0]
                # The watcher sees only what is committed: the tables that existed before.
                existing = {
                    row[0]
                    for row in watcher.execute(
                        "SELECT oid::int8 FROM pg_class"
                        " WHERE oid::int8 = ANY(%s) AND relkind IN ('r', 'p', 'm')",
                        ([oid for oid, _, _ in locks],),
                    )
                }
        except psycopg.Error as error:
            if waited:
                raise TrialAbandoned("another session waited for the trial") from error
            if isinstance(error, psycopg.errors.LockNotAvailable):
                raise TrialAbandoned("a lock was not free in time") from error
            raise
        finally:
            if xid is not None and blind:
                with connect() as fresh:
                    fresh.autocommit = True
                    _require_not_committed(fresh, xid)
            elif xid is not None:
                _require_not_committed(watcher, xid)
        if waited:
            raise TrialAbandoned("another session waited for the trial")
        seconds = time.monotonic() - started
    held = [
        f"{mode} on {name}" for oid, name, mode in locks if oid in existing and mode in _BLOCKING
    ]
    if held:
        warnings.warn(
            f"the trial held {', '.join(held)} for {seconds:.2f} s",
            LocksHeldWarning,
            stacklevel=2,
        )
    return Trial(result, seconds, tuple((name, mode) for _, name, mode in locks))


def _require_not_committed(watcher: psycopg.Connection[Any], xid: str) -> None:
    deadline = time.monotonic() + 5.0
    while True:
        row = watcher.execute("SELECT pg_xact_status(%s::xid8)", (xid,)).fetchone()
        status = row[0] if row else None
        if status == "committed":
            raise TrialCommitted(f"transaction {xid} of the trial was committed")
        # A terminated session needs a moment until its transaction is marked as aborted.
        if status != "in progress" or time.monotonic() > deadline:
            return
        time.sleep(0.01)
