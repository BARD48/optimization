"""A fast way that may fail, without losing the transaction around it.

A bulk statement is fast but fails on one bad row; then the rows are handled one by one. If the
failure takes the whole transaction with it, everything done before has to be done again. A
savepoint limits the damage to the attempt.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def with_fallback(
    connection: sqlite3.Connection,
    fast: Callable[[sqlite3.Connection], T],
    slow: Callable[[sqlite3.Connection], T],
    *,
    on: type[Exception] | tuple[type[Exception], ...],
) -> T:
    """Return ``fast(connection)``, or ``slow(connection)`` if it raised one of the errors ``on``.

    What ``fast`` wrote before it failed is undone; what the open transaction held before the call
    stays. Any other error of ``fast``, and every error of ``slow``, passes through, and then the
    transaction is as it was before the call. Cancellation and ``KeyboardInterrupt`` are such
    errors: they are never taken for a reason to try the slow way.

    Without an open transaction the call is one of its own and commits. Neither function may commit
    or roll back. If the database itself ended the whole transaction, the earlier work is gone, so
    the original error is raised instead of running ``slow`` on its own.

    Raises ``ValueError`` unless ``on`` names subclasses of ``Exception``. Name the narrowest ones:
    a wrong table name would otherwise look like a reason to go slow for ever.
    """
    errors = on if isinstance(on, tuple) else (on,)
    if not errors or not all(isinstance(e, type) and issubclass(e, Exception) for e in errors):
        raise ValueError("on must name one or more subclasses of Exception")
    # Outside a transaction a savepoint opens one, and releasing it commits.
    connection.execute("SAVEPOINT with_fallback")
    try:
        failed = False
        try:
            result = fast(connection)
        except errors:
            if not connection.in_transaction:
                raise
            connection.execute("ROLLBACK TO with_fallback")
            failed = True
        if failed:
            result = slow(connection)
        connection.execute("RELEASE with_fallback")
    except BaseException:
        if connection.in_transaction:
            connection.execute("ROLLBACK TO with_fallback")
            connection.execute("RELEASE with_fallback")
        raise
    return result
