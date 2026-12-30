"""The usual way: roll everything back, and do the whole transaction again without the fast step."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def with_retry(
    connection: sqlite3.Connection,
    earlier: Callable[[sqlite3.Connection], object],
    fast: Callable[[sqlite3.Connection], T],
    slow: Callable[[sqlite3.Connection], T],
    *,
    on: type[Exception] | tuple[type[Exception], ...],
) -> T:
    """``earlier`` is the work before the risky step. If that step fails, it runs a second time."""
    for step in (fast, slow):
        connection.execute("BEGIN")
        try:
            earlier(connection)
            result = step(connection)
            connection.execute("COMMIT")
            return result
        except BaseException as error:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            if step is slow or not isinstance(error, on):
                raise
    raise AssertionError("one of the two steps returns or raises")
