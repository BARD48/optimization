"""An index for every foreign key on the side of the children.

A database indexes the parent's key by itself, not the column that refers to it. Deleting a parent
then reads the whole child table to make sure that nothing refers to it, once per deleted row.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass


@dataclass(frozen=True)
class MissingIndex:
    """``columns`` of ``table`` refer to the table ``parent`` and no index starts with them."""

    table: str
    columns: tuple[str, ...]
    parent: str


def _quoted(name: str) -> str:
    # These names come from the schema itself, where any character is allowed.
    return '"' + name.replace('"', '""') + '"'


def _is_served(connection: sqlite3.Connection, table: str, columns: tuple[str, ...]) -> bool:
    """Whether an index over all rows starts with these columns, in any order among themselves."""
    key = connection.execute(
        "SELECT name, upper(type) FROM pragma_table_info(?) WHERE pk > 0", (table,)
    ).fetchall()
    if len(key) == 1 and key[0][1] == "INTEGER" and columns == (key[0][0],):
        return True  # the table itself is ordered by an INTEGER PRIMARY KEY
    indexes = connection.execute(
        "SELECT name FROM pragma_index_list(?) WHERE partial = 0", (table,)
    ).fetchall()
    for (index,) in indexes:
        first = connection.execute(
            "SELECT name FROM pragma_index_info(?) ORDER BY seqno LIMIT ?", (index, len(columns))
        )
        if {name for (name,) in first} == set(columns):
            return True
    return False


def missing_reference_indexes(connection: sqlite3.Connection) -> list[MissingIndex]:
    """Foreign keys of the main database whose child columns no index starts with.

    Only the schema is read. An index with a condition does not count, nor one that has the columns
    behind others. Two foreign keys over the same columns are reported once.
    """
    references = connection.execute(
        """
        SELECT t.name, f.id, f."table", f."from"
        FROM sqlite_master AS t, pragma_foreign_key_list(t.name) AS f
        WHERE t.type = 'table' ORDER BY t.name, f.id, f.seq
        """
    ).fetchall()
    grouped: dict[tuple[str, int, str], list[str]] = {}
    for table, number, parent, column in references:
        grouped.setdefault((table, number, parent), []).append(column)
    missing: dict[tuple[str, frozenset[str]], MissingIndex] = {}
    for (table, _, parent), columns in grouped.items():
        if not _is_served(connection, table, tuple(columns)):
            found = MissingIndex(table, tuple(columns), parent)
            missing.setdefault((table, frozenset(columns)), found)
    return list(missing.values())


@contextmanager
def _all_or_nothing(connection: sqlite3.Connection) -> Iterator[None]:
    """A transaction of its own, or a savepoint when the caller has one open."""
    nested = connection.in_transaction
    try:
        connection.execute("SAVEPOINT reference_indexes" if nested else "BEGIN IMMEDIATE")
        yield
        connection.execute("RELEASE reference_indexes" if nested else "COMMIT")
    except BaseException:
        if connection.in_transaction:  # some errors make SQLite end the transaction by itself
            connection.execute("ROLLBACK TO reference_indexes" if nested else "ROLLBACK")
            if nested:
                connection.execute("RELEASE reference_indexes")
        raise


def ensure_reference_indexes(connection: sqlite3.Connection) -> list[str]:
    """Create what :func:`missing_reference_indexes` reports; return the names of the new indexes.

    All of them or none. Commits by itself unless a transaction is open. A second call finds
    nothing to do. Building an index reads its table once and blocks other writers meanwhile.
    """
    created = []
    with _all_or_nothing(connection):
        for gap in missing_reference_indexes(connection):
            wanted = name = "_".join((gap.table, *gap.columns, "fk"))
            number = 1
            while connection.execute(
                "SELECT 1 FROM sqlite_master WHERE name = ? COLLATE NOCASE", (name,)
            ).fetchone():
                number += 1
                name = f"{wanted}{number}"
            columns = ", ".join(map(_quoted, gap.columns))
            connection.execute(f"CREATE INDEX {_quoted(name)} ON {_quoted(gap.table)} ({columns})")
            created.append(name)
    return created
