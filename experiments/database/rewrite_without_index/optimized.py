"""One count per question instead of one pass for all, and a check of what it would read.

The rewrite is fast because every count finds its answer in an index. On a table without such
indexes the same statement reads the whole table once for each question. ``whole_table_reads`` tells
which of the two would happen, before the statement is adopted.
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


def _statement(table: str, conditions: Mapping[str, str]) -> str:
    source = _quoted(table)
    counts = (f"(SELECT count(*) FROM {source} WHERE {sql})" for sql in conditions.values())
    return f"SELECT {', '.join(counts)}"


def count_each(
    connection: sqlite3.Connection,
    table: str,
    conditions: Mapping[str, str],
    parameters: Mapping[str, Any] | None = None,
) -> dict[str, int]:
    """Count the rows that meet each condition: ``{label: SQL condition}`` to counts.

    The conditions are SQL written in the program; values go in as named parameters. The numbers
    are right with and without indexes, only the work differs. ``ValueError`` for a bad table name,
    ``sqlite3.Error`` for a bad condition.
    """
    if not conditions:
        return {}
    row = connection.execute(_statement(table, conditions), parameters or {}).fetchone()
    return dict(zip(conditions, row, strict=True))


def whole_table_reads(
    connection: sqlite3.Connection,
    table: str,
    conditions: Mapping[str, str],
    parameters: Mapping[str, Any] | None = None,
) -> int:
    """How many of the counts would read the whole table, according to SQLite's plan.

    One pass over the table answers all questions with one such read. With two or more here the
    rewrite does more work than the statement it replaces. Nothing is counted or changed.
    """
    if not conditions:
        return 0
    _quoted(table)
    plan = connection.execute(
        f"EXPLAIN QUERY PLAN {_statement(table, conditions)}", parameters or {}
    )
    # Before SQLite 3.36 the plan says SCAN TABLE x. A scan of an index has more words after x.
    steps = [str(row[3]).replace("SCAN TABLE ", "SCAN ") for row in plan]
    return steps.count(f"SCAN {table}")
