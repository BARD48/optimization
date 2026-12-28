"""Apply a schema change that waits for its lock only a moment at a time.

Most ``ALTER TABLE`` statements take microseconds, but need a lock that excludes everybody. If
one long query is running, the statement waits, and every query that comes later waits behind it:
the table is closed although nothing has changed yet. Here the statement gives up after a short
wait, lets the queue go on, and tries again later.
"""

from __future__ import annotations

import random
import time
from collections.abc import Callable, Iterable
from typing import Any, LiteralString

import psycopg
from psycopg import sql
from psycopg.pq import TransactionStatus


class SchemaBusy(RuntimeError):
    """No attempt got its locks. Nothing was changed; it is safe to run the change again."""


def change_schema(
    connection: psycopg.Connection[Any],
    name: str,
    statements: Iterable[LiteralString],
    *,
    lock_seconds: float = 0.5,
    attempts: int = 20,
    first_pause: float = 0.5,
    longest_pause: float = 30.0,
    ledger: str = "schema_change",
    sleep: Callable[[float], object] = time.sleep,
    chance: Callable[[], float] = random.random,
) -> bool:
    """Run ``statements`` in one transaction, once in the life of this database.

    Returns ``True`` if they were applied now and ``False`` if a change called ``name`` had been
    applied before. The table ``ledger`` remembers the names; it is written in the transaction of
    the change, so after a crash the change either is complete and known, or never happened.

    Each lock is waited for at most ``lock_seconds``. After that the transaction is rolled back,
    which lets everybody who queued behind it go on, and tried again after a pause that doubles
    up to ``longest_pause``, partly random. When all ``attempts`` are used, :class:`SchemaBusy`
    is raised. Any other error is raised at once.

    Several processes may call this together: one applies the change while the others step back.
    ``connection`` must not be in a transaction, whose locks would be held during the pauses.
    """
    if lock_seconds <= 0 or attempts < 1 or not 0 <= first_pause <= longest_pause:
        raise ValueError("lock_seconds and attempts must be positive, and the pauses in order")
    if connection.info.transaction_status != TransactionStatus.IDLE:
        raise ValueError("a schema change must begin its own transaction")
    changes = list(statements)
    pause = first_pause
    for attempt in range(attempts):
        if attempt:
            sleep(pause * (0.5 + chance() / 2))
            pause = min(pause * 2, longest_pause)
        try:
            with connection.transaction():
                applied = _apply(connection, name, changes, lock_seconds, ledger)
        except (psycopg.errors.LockNotAvailable, psycopg.errors.DeadlockDetected):
            continue
        if applied is not None:
            return applied
    raise SchemaBusy(f"{name}: no lock in {attempts} attempts of {lock_seconds:g} s")


def _apply(
    connection: psycopg.Connection[Any],
    name: str,
    statements: list[LiteralString],
    lock_seconds: float,
    ledger: str,
) -> bool | None:
    """One attempt. ``None``: another process is changing the schema at this moment."""
    milliseconds = max(1, round(lock_seconds * 1000))
    connection.execute("SELECT set_config('lock_timeout', %s, true)", (str(milliseconds),))
    row = connection.execute(
        "SELECT pg_try_advisory_xact_lock(hashtextextended('schema change ' || %s, 0))", (ledger,)
    ).fetchone()
    if not (row and row[0]):
        return None
    table = sql.Identifier(*ledger.split("."))
    connection.execute(
        sql.SQL(
            "CREATE TABLE IF NOT EXISTS {}"
            " (name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
        ).format(table)
    )
    entry = sql.SQL("INSERT INTO {} (name) VALUES (%s) ON CONFLICT DO NOTHING").format(table)
    if connection.execute(entry, (name,)).rowcount == 0:
        return False
    for statement in statements:
        connection.execute(statement)
    return True
