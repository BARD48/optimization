"""Time a write path on the real data, and keep the data as it was.

A toy copy answers for toy data. Here the real write code runs on the real database inside a
transaction that is always rolled back, so it meets the real indexes, triggers and row counts. The
connection is guarded: code that commits by itself is stopped. The timings are kept outside the
transaction, so they survive the rollback. The price of the commit is not measured.
"""

from __future__ import annotations

import hashlib
import sqlite3
import statistics
import time
from collections.abc import Callable, Hashable
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

R = TypeVar("R")


class CommitRefused(Exception):
    """The write code tried to end the transaction, or did so."""


class StateChanged(Exception):
    """The data differ after the measurement. Something escaped the rollback."""


@dataclass(frozen=True)
class RolledBackCost(Generic[R]):
    """``seconds`` of each repetition, without the commit; ``result`` of the first one.

    ``rows_changed`` is what SQLite counts per repetition, including rows changed by triggers;
    ``None`` on PostgreSQL.
    """

    result: R
    seconds: tuple[float, ...]
    rows_changed: int | None

    @property
    def median(self) -> float:
        return statistics.median(self.seconds)


def sqlite_digest(connection: sqlite3.Connection) -> str:
    """A digest of schema and rows of a SQLite database. Reads everything."""
    digest = hashlib.sha256()
    for line in connection.iterdump():
        digest.update(line.encode("utf-8", "surrogatepass") + b"\0")
    return digest.hexdigest()


def measure_rolled_back(
    connection: Any,
    write: Callable[[Any], R],
    *,
    repeats: int = 3,
    clock: Callable[[], float] = time.perf_counter,
    digest: Callable[[Any], Hashable] | None = None,
) -> RolledBackCost[R]:
    """Run ``write(connection)`` ``repeats`` times, each in a transaction that is rolled back.

    ``connection`` is a ``sqlite3`` or psycopg connection without an open transaction. Effects
    outside of the database, such as messages, files or calls, are not undone: replace them before
    calling. Neither are sequence values on PostgreSQL. Locks are held while ``write`` runs.

    With ``digest`` the state is read before and after and compared; :func:`sqlite_digest` does it
    for SQLite. Raises :class:`CommitRefused` if ``write`` commits or rolls back by itself,
    :class:`StateChanged` if the digests differ, and what ``write`` raises.
    """
    if repeats < 1:
        raise ValueError("repeats must be at least 1")
    before = digest(connection) if digest else None
    run = _sqlite if isinstance(connection, sqlite3.Connection) else _postgresql
    seconds: list[float] = []
    results: list[R] = []
    changed: int | None = None
    for _ in range(repeats):
        result, taken, rows = run(connection, write, clock)
        seconds.append(taken)
        changed = rows if not results else changed
        results.append(result)
    if digest and digest(connection) != before:
        raise StateChanged("the data differ from before the measurement")
    return RolledBackCost(results[0], tuple(seconds), changed)


def _sqlite(
    connection: sqlite3.Connection, write: Callable[[Any], R], clock: Callable[[], float]
) -> tuple[R, float, int]:
    if connection.in_transaction:
        raise ValueError("the connection is already in a transaction")
    refused: list[str] = []

    def guard(action: int, first: str | None, *_: object) -> int:
        if action == sqlite3.SQLITE_TRANSACTION:
            refused.append(str(first))
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK

    connection.execute("BEGIN")
    try:
        connection.set_authorizer(guard)
        before = connection.total_changes
        try:
            start = clock()
            result = write(connection)
            taken = clock() - start
        except sqlite3.DatabaseError as error:
            if refused:
                raise CommitRefused(f"the write code tried to {refused[0]}") from error
            raise
        finally:
            connection.set_authorizer(None)
        if refused:
            raise CommitRefused(f"the write code tried to {refused[0]}")
        if not connection.in_transaction:
            raise CommitRefused("the transaction ended inside the write code")
        return result, taken, connection.total_changes - before
    finally:
        if connection.in_transaction:
            connection.execute("ROLLBACK")


def _postgresql(
    connection: Any, write: Callable[[Any], R], clock: Callable[[], float]
) -> tuple[R, float, None]:
    from psycopg.pq import TransactionStatus

    if connection.info.transaction_status != TransactionStatus.IDLE:
        raise ValueError("the connection is already in a transaction")
    own = "SELECT pg_current_xact_id_if_assigned()::text"
    # psycopg itself refuses commit() and rollback() inside this block.
    with connection.transaction(force_rollback=True):
        xid = connection.execute("SELECT pg_current_xact_id()::text").fetchone()[0]
        start = clock()
        result = write(connection)
        taken = clock() - start
        idle = connection.info.transaction_status == TransactionStatus.IDLE
        if idle or connection.execute(own).fetchone()[0] != xid:
            raise CommitRefused("the write code ended the transaction by itself")
    return result, taken, None
