"""A large delete in small transactions.

One ``DELETE`` for a million rows holds its locks until the last row is gone, and writes everything
into the log before anything is final. In batches, other writers get their turn in between, and a
stopped job has done part of its work instead of none.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Mapping
from typing import Any


def _quoted(name: str) -> str:
    """The name in quotes. Anything but a plain name is refused, so no SQL can hide in it."""
    if not name.isidentifier():
        raise ValueError(f"not a plain table or column name: {name!r}")
    return f'"{name}"'


def delete_in_batches(
    connection: sqlite3.Connection,
    table: str,
    where: str,
    parameters: Mapping[str, Any] | None = None,
    *,
    key: str = "rowid",
    size: int = 1000,
    progress: Callable[[int], None] | None = None,
    stop: Callable[[], bool] | None = None,
) -> int:
    """Delete the rows of ``table`` that meet ``where``; return how many were deleted.

    The table is walked once in the order of the unique column ``key``, about ``size`` matching rows
    at a time. Each batch is committed before the next is looked for. In between, no transaction is
    open: ``progress(deleted so far)`` is called, and may wait to leave room for others, and then
    ``stop()`` is asked, which ends the job when it returns true.

    After an error or a stop the finished batches stay deleted. Call the function again to go on.
    A row that begins to match behind the place already reached is left for the next call.

    ``where`` is SQL written in the program, never text from a user; values go in as ``:name``
    through ``parameters``, where names with ``velopt_`` are taken. Raises ``ValueError`` for bad
    arguments and ``RuntimeError`` inside an open transaction, which would undo the whole purpose.
    """
    if size < 1:
        raise ValueError("size must be at least 1")
    if connection.in_transaction:
        raise RuntimeError("a transaction is open; batches need transactions of their own")
    source = _quoted(table)
    place = f"{source}.{_quoted(key)}"
    values = dict(parameters or {})
    after = "1 = 1"
    deleted = 0
    while stop is None or not stop():
        # Looking for the end of the batch takes no write lock, however many rows it passes.
        last, found = connection.execute(
            f"SELECT max(place), count(*) FROM (SELECT {place} AS place FROM {source} "
            f"WHERE {after} AND ({where}) ORDER BY {place} LIMIT :velopt_size)",
            {**values, "velopt_size": size},
        ).fetchone()
        if not found:
            break
        try:
            connection.execute("BEGIN IMMEDIATE")
            deleted += connection.execute(
                f"DELETE FROM {source} WHERE {after} AND {place} <= :velopt_last AND ({where})",
                {**values, "velopt_last": last},
            ).rowcount
            connection.execute("COMMIT")
        except BaseException:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        after = f"{place} > :velopt_after"
        values["velopt_after"] = last
        if progress is not None:
            progress(deleted)
        if found < size:
            break
    return deleted
