"""Refresh derived data when something changed, once for all processes.

Writers raise a version number in their own transaction. A refresher claims the newest version in
one short transaction and notes it as done after its work, so a change that arrives during the work
leaves the two numbers different and leads to one more refresh.
"""

from __future__ import annotations

import math
import sqlite3
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager


def _quoted(name: str) -> str:
    """The name in quotes. Anything but a plain name is refused, so no SQL can hide in it."""
    if not name.isidentifier():
        raise ValueError(f"not a plain table name: {name!r}")
    return f'"{name}"'


@contextmanager
def _transaction(connection: sqlite3.Connection) -> Iterator[None]:
    """Take the write lock at once, or use the open transaction; commit, or roll back on error."""
    try:
        if not connection.in_transaction:
            connection.execute("BEGIN IMMEDIATE")
        yield
        connection.execute("COMMIT")
    except BaseException:
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        raise


class RefreshGate:
    """Decides which process refreshes ``name``, and when.

    Between the starts of two refreshes lie at least ``interval`` seconds, over all processes that
    use the same table. Choose it longer than a refresh takes. ``clock`` gives seconds that all
    processes agree on. An object belongs to its connection; every thread and process has its own.
    """

    def __init__(
        self,
        connection: sqlite3.Connection,
        name: str,
        interval: float,
        *,
        table: str = "refresh_gates",
        clock: Callable[[], float] = time.time,
    ) -> None:
        if not (math.isfinite(interval) and interval >= 0):
            raise ValueError("interval must be a number of seconds, 0 or more")
        self._connection, self._name, self._interval = connection, name, interval
        self._table, self._clock = _quoted(table), clock

    def create(self) -> None:
        """Create the table and the row of this gate unless they exist, and commit.

        A new gate counts as changed, so that the derived data is built once.
        """
        with _transaction(self._connection):
            self._connection.execute(
                f"CREATE TABLE IF NOT EXISTS {self._table} (name TEXT PRIMARY KEY NOT NULL, "
                "changed INTEGER NOT NULL DEFAULT 1, refreshed INTEGER NOT NULL DEFAULT 0, "
                "claim INTEGER NOT NULL DEFAULT 0, claimed_at REAL)"
            )
            self._connection.execute(
                f"INSERT INTO {self._table} (name) VALUES (?) ON CONFLICT DO NOTHING", (self._name,)
            )

    def mark(self) -> None:
        """Say that the source changed. Call it in the transaction that changes it.

        The mark becomes visible with the caller's commit and vanishes with a rollback.
        ``LookupError`` if ``create`` was never called for this gate.
        """
        marked = self._connection.execute(
            f"UPDATE {self._table} SET changed = changed + 1 WHERE name = ?", (self._name,)
        )
        if marked.rowcount == 0:
            raise LookupError(f"there is no refresh gate {self._name!r}, call create() first")

    def refresh(self, action: Callable[[], object]) -> bool:
        """Run ``action`` if there is something to do and nobody else took it; say whether it ran.

        No transaction is open when ``action`` starts. What it writes with the same connection and
        leaves open is committed together with the note that the refresh is done.

        If ``action`` raises, its open writes are rolled back, the error passes through, and the
        next try is possible after the interval; the same holds if the process dies.
        ``RuntimeError`` if a transaction is open at the call.
        """
        if self._connection.in_transaction:
            raise RuntimeError("commit before refresh(), it has to see and commit its own claim")
        if self._due() is None:  # a plain read: most calls end here and take no write lock
            return False
        with _transaction(self._connection):
            due = self._due()
            if due is None:
                return False
            version, claim = due
            self._connection.execute(
                f"UPDATE {self._table} SET claim = ?, claimed_at = ? WHERE name = ?",
                (claim, self._clock(), self._name),
            )
        try:
            action()
        except BaseException:
            if self._connection.in_transaction:
                self._connection.execute("ROLLBACK")
            raise
        with _transaction(self._connection):
            done = self._connection.execute(
                f"UPDATE {self._table} SET refreshed = ? WHERE name = ? AND claim = ?",
                (version, self._name, claim),
            )
            if done.rowcount == 0:
                # Slower than the interval, and another refresh has begun. Whose result came last
                # is unknown, so one more refresh has to settle it.
                self.mark()
        return True

    def _due(self) -> tuple[int, int] | None:
        """The version to refresh and the number of the next claim, or None."""
        row: tuple[int, int] | None = self._connection.execute(
            f"SELECT changed, claim + 1 FROM {self._table} WHERE name = ? AND changed > refreshed "
            # abs: a clock set back must not close the gate for longer than the interval
            "AND (claimed_at IS NULL OR abs(? - claimed_at) >= ?)",
            (self._name, self._clock(), self._interval),
        ).fetchone()
        return row
