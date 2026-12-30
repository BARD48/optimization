"""A connection pool whose users cannot leave anything behind for the next one.

A connection is more than a wire: it has a transaction, settings, temporary tables, attached
files and, in Python, row and text factories. All of that stays when a pooled connection changes
hands. Here the state is noted when a connection is new. On return, what can be undone is undone,
and then the state is read again. Only if it is the same as in the beginning does the connection
go back; anything else, an error during the reset included, costs the connection.
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager, suppress
from typing import Any

#: Settings that are read when a connection is new, and set back and compared on return.
PRAGMAS = (
    *("foreign_keys", "query_only", "synchronous", "busy_timeout", "temp_store", "cache_size"),
    *("recursive_triggers", "ignore_check_constraints", "read_uncommitted", "locking_mode"),
)
_ATTRIBUTES = ("row_factory", "text_factory", "isolation_level", "autocommit")


class PoolBusy(TimeoutError):
    """All connections were in use for the whole time a caller was willing to wait."""


def _rows(connection: sqlite3.Connection, query: str) -> list[tuple[Any, ...]]:
    return connection.execute(query).fetchall()


def _state(connection: sqlite3.Connection, pragmas: Sequence[str]) -> dict[str, Any]:
    """Everything that is compared. Call it with the default row and text factory in place."""
    return {
        "in_transaction": connection.in_transaction,
        "settings": {name: _rows(connection, f"PRAGMA main.{name}") for name in pragmas},
        "like": _rows(connection, "SELECT 'a' LIKE 'A'"),  # its setting cannot be read
        "temporary": sorted(_rows(connection, "SELECT type, name FROM sqlite_temp_master")),
        # "temp" is listed from its first use on; what is in it is compared above.
        "attached": [
            row[1:] for row in _rows(connection, "PRAGMA database_list") if row[1] != "temp"
        ],
    }


def _quoted(name: str) -> str:
    # These names come from the database itself, where any character is allowed.
    return '"' + name.replace('"', '""') + '"'


def _undo(connection: sqlite3.Connection, found: dict[str, Any], state: dict[str, Any]) -> None:
    """Set back what can be set back. Whether it worked is for the caller to find out."""
    for name, value in state["settings"].items():
        if found["settings"][name] != value:
            connection.execute(f"PRAGMA main.{name} = {value[0][0]}")
    for kind, name in found["temporary"]:
        if (kind, name) not in state["temporary"] and not name.startswith("sqlite_"):
            connection.execute(f"DROP {kind} IF EXISTS temp.{_quoted(name)}")
    for name, file in found["attached"]:
        if (name, file) not in state["attached"]:
            connection.execute(f"DETACH {_quoted(name)}")


class CleanPool:
    """At most ``size`` connections for any number of threads.

    ``connect`` must pass ``check_same_thread=False``, because a connection serves one thread
    after the other, never two at once. What it sets up counts as clean: settings, temporary
    tables, attached files, factories. Trace, progress and authorizer callbacks do not: they are
    removed on every return.
    """

    def __init__(
        self,
        connect: Callable[[], sqlite3.Connection],
        size: int,
        *,
        pragmas: Sequence[str] = PRAGMAS,
    ) -> None:
        if size < 1:
            raise ValueError("size must be at least 1")
        if not all(name.isidentifier() for name in pragmas):
            raise ValueError("pragmas must be plain names")
        self._connect, self._pragmas = connect, tuple(pragmas)
        self._slots = threading.BoundedSemaphore(size)
        self._lock = threading.Lock()
        self._idle: list[tuple[sqlite3.Connection, dict[str, Any], dict[str, Any]]] = []
        self._closed = False
        #: Connections that did not come back clean, and were closed instead of kept.
        self.discarded = 0

    def __enter__(self) -> CleanPool:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    @contextmanager
    def connection(self, timeout: float | None = None) -> Iterator[sqlite3.Connection]:
        """Lend a connection for the block. What the block did not commit is rolled back.

        Waits up to ``timeout`` seconds, or without limit; then raises :class:`PoolBusy`. Do not
        use the connection, or a cursor of it, after the block.
        """
        if not self._slots.acquire(timeout=timeout):
            raise PoolBusy(f"no connection was returned within {timeout} seconds")
        try:
            with self._lock:
                if self._closed:
                    raise RuntimeError("the pool is closed")
                lent = self._idle.pop() if self._idle else None
            connection, attributes, state = lent or self._open()
            kept = False
            try:
                yield connection
            finally:
                try:
                    clean = self._restore(connection, attributes, state)
                    with self._lock:
                        kept = clean and not self._closed
                        self.discarded += not clean
                        if kept:
                            self._idle.append((connection, attributes, state))
                finally:
                    if not kept:
                        with suppress(sqlite3.Error):
                            connection.close()
        finally:
            self._slots.release()

    def close(self) -> None:
        """Close the idle connections now, and those in use as soon as they come back."""
        with self._lock:
            self._closed = True
            idle, self._idle = self._idle, []
        for connection, _, _ in idle:
            connection.close()

    def _open(self) -> tuple[sqlite3.Connection, dict[str, Any], dict[str, Any]]:
        connection = self._connect()
        try:
            attributes = {
                name: getattr(connection, name) for name in _ATTRIBUTES if hasattr(connection, name)
            }
            connection.row_factory, connection.text_factory = None, str
            state = _state(connection, self._pragmas)
            if state["in_transaction"]:
                raise ValueError("connect must not leave a transaction open")
            for name, value in attributes.items():
                setattr(connection, name, value)
        except BaseException:
            connection.close()
            raise
        return connection, attributes, state

    def _restore(
        self, connection: sqlite3.Connection, attributes: dict[str, Any], state: dict[str, Any]
    ) -> bool:
        """Undo what can be undone, then say whether the connection is as it was when new."""
        try:
            connection.set_authorizer(None)
            connection.set_progress_handler(None, 0)
            connection.set_trace_callback(None)
            connection.row_factory, connection.text_factory = None, str
            if connection.in_transaction:
                connection.rollback()
            for name in _ATTRIBUTES[2:]:
                if name in attributes:
                    setattr(connection, name, attributes[name])
            if connection.in_transaction:  # with autocommit=False a rollback opens the next one
                connection.rollback()
            # With a half-read statement around, this also stops the next one: such a statement
            # still reads the past, and only its owner could finish it.
            connection.interrupt()
            found = _state(connection, self._pragmas)
            if found != state:
                _undo(connection, found, state)
                found = _state(connection, self._pragmas)
            for name, value in attributes.items():
                setattr(connection, name, value)
        except Exception:
            return False  # not provably clean
        return found == state
