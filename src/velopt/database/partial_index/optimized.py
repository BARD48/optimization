"""An index with a condition: it holds the rare rows and nothing else.

A query for a few rows out of many reads the whole table if no index knows them. An ordinary index
on the flag knows them, together with every row nobody asks for. A partial index is as small as the
answer, and writes of ordinary rows do not touch it.
"""

from __future__ import annotations

import sqlite3
import zlib
from collections.abc import Sequence
from dataclasses import dataclass


class NotSelective(ValueError):
    """Too many rows meet the condition; reading the table is about as good. See ``share``."""

    def __init__(self, share: float, limit: float) -> None:
        super().__init__(f"{share:.1%} of the rows meet the condition, the limit is {limit:.1%}")
        self.share = share


@dataclass(frozen=True)
class PartialIndex:
    """The index, and the ``condition`` a query must repeat word for word to be served by it."""

    name: str
    condition: str
    created: bool


def _quoted(name: str) -> str:
    """The name in quotes. Anything but a plain name is refused, so no SQL can hide in it."""
    if not name.isidentifier():
        raise ValueError(f"not a plain table or column name: {name!r}")
    return f'"{name}"'


def ensure_partial_index(
    connection: sqlite3.Connection,
    table: str,
    columns: Sequence[str],
    condition: str,
    *,
    max_share: float = 0.1,
) -> PartialIndex:
    """Create an index on ``columns`` for the rows of ``table`` that meet ``condition``.

    ``condition`` is SQL written in the program, never text from a user; it becomes part of the
    schema, so it holds constants and no parameters. The name follows from the arguments: a second
    call finds the index and does nothing. The first call reads the table once to learn how rare
    the rows are. An empty table counts as rare.

    Raises :class:`NotSelective` when more than ``max_share`` of the rows meet the condition,
    ``ValueError`` for bad names, and ``sqlite3.OperationalError`` for an unknown column or a
    condition SQLite does not accept. Commits by itself unless a transaction is open.
    """
    if not columns:
        raise ValueError("at least one column")
    if not 0 < max_share <= 1:
        raise ValueError("max_share must be above 0 and at most 1")
    source = _quoted(table)
    names = [_quoted(column) for column in columns]
    index = f"{table}_{'_'.join(columns)}_{zlib.crc32(condition.encode()):08x}"
    known = "SELECT 1 FROM sqlite_master WHERE type = 'index' AND name = ?"
    if connection.execute(known, (index,)).fetchone():
        return PartialIndex(index, condition, created=False)
    # In an index an unknown quoted name would pass for a text constant; in this query it fails.
    checked = ", ".join(f"{source}.{name}" for name in names)
    connection.execute(f"SELECT {checked} FROM {source} WHERE {condition} LIMIT 0").close()
    rows, rare = connection.execute(
        f"SELECT count(*), count(CASE WHEN {condition} THEN 1 END) FROM {source}"
    ).fetchone()
    if rare > rows * max_share:
        raise NotSelective(rare / rows, max_share)
    connection.execute(f'CREATE INDEX "{index}" ON {source} ({", ".join(names)}) WHERE {condition}')
    return PartialIndex(index, condition, created=True)
