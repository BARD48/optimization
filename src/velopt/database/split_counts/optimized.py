"""Several counts over one table, each as a question of its own, in one statement.

One pass with a conditional sum per question looks efficient, but it has to open every row. A count
on its own can be answered from an index alone. All counts stand in one statement, so they still
describe one state of the table.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from typing import Any


def _quoted(name: str) -> str:
    """The name in quotes. Anything but a plain name is refused, so no SQL can hide in it."""
    if not name.isidentifier():
        raise ValueError(f"not a plain table or column name: {name!r}")
    return f'"{name}"'


def count_each(
    connection: sqlite3.Connection,
    table: str,
    conditions: Mapping[str, str],
    parameters: Mapping[str, Any] | None = None,
) -> dict[str, int]:
    """Count the rows of ``table`` that meet each condition: ``{label: SQL condition}`` to counts.

    The conditions are SQL written in the program, never text from a user; values go in as named
    parameters (``:name``) through ``parameters``. A condition that is NULL for a row does not count
    it. Each count uses an index of its own if there is one that covers its condition; without such
    indexes this reads the table once per condition and is slower than one pass.

    Raises ``ValueError`` for a bad table name; errors in a condition are ``sqlite3.Error``.
    """
    source = _quoted(table)
    if not conditions:
        return {}
    counts = (f"(SELECT count(*) FROM {source} WHERE {sql})" for sql in conditions.values())
    row = connection.execute(f"SELECT {', '.join(counts)}", parameters or {}).fetchone()
    return dict(zip(conditions, row, strict=True))
