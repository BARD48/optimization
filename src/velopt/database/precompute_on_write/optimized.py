"""The successor of every version, kept up to date by the writes.

"Only current versions, please" joins a table of versions with itself in every query, to see
whether a newer one exists. The answer changes only when a version is written. So the write stores
it: triggers keep a table of links in step, and a query reads the answer.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any


def _quoted(name: str) -> str:
    """The name in quotes. Anything but a plain name is refused, so no SQL can hide in it."""
    if not name.isidentifier():
        raise ValueError(f"not a plain table or column name: {name!r}")
    return f'"{name}"'


@contextmanager
def _all_or_nothing(connection: sqlite3.Connection) -> Iterator[None]:
    """A transaction of its own, or a savepoint when the caller has one open."""
    nested = connection.in_transaction
    try:
        connection.execute("SAVEPOINT version_links" if nested else "BEGIN IMMEDIATE")
        yield
        connection.execute("RELEASE version_links" if nested else "COMMIT")
    except BaseException:
        if connection.in_transaction:  # some errors make SQLite end the transaction by itself
            connection.execute("ROLLBACK TO version_links" if nested else "ROLLBACK")
            if nested:
                connection.execute("RELEASE version_links")
        raise


class VersionLinks:
    """For every row of ``table`` the key of the next version in its series.

    Rows with the same ``series`` are versions of one thing, in the order of ``version`` and then
    of the unique ``key``. A row whose series or version is NULL has no successor and is nobody's.
    The links live in the table ``<table>_links (key, newer)``, which other queries may join.
    """

    def __init__(
        self, connection: sqlite3.Connection, table: str, *, key: str, series: str, version: str
    ) -> None:
        self._connection = connection
        self._name = table
        self._table, self._links = _quoted(table), _quoted(f"{table}_links")
        self._key, self._series, self._version = map(_quoted, (key, series, version))

    def _neighbour(self, row: str, *, newer: bool) -> str:
        """The key of the version directly after or before the place of ``row`` (NEW or OLD)."""
        sign, way = (">", "ASC") if newer else ("<", "DESC")
        key, version = self._key, self._version
        return (
            f"(SELECT +n.{key} FROM {self._table} AS n "
            f"WHERE n.{self._series} = {row}.{self._series}"
            f" AND (n.{version}, n.{key}) {sign} ({row}.{version}, {row}.{key})"
            f" ORDER BY n.{version} {way}, n.{key} {way} LIMIT 1)"
        )

    def _statements(self) -> Iterator[str]:
        links, key = self._links, self._key
        columns = f"{self._series}, {self._version}, {key}"
        # The + takes away a column's type. Without it the types of the two keys would have to be
        # reconciled for each row, and SQLite would not use the index of the links.
        # The version before a removed one now leads to the one behind it ...
        remove = (
            f"DELETE FROM {links} WHERE key = +OLD.{key}; "
            f"UPDATE {links} SET newer = {self._neighbour('OLD', newer=True)} "
            f"WHERE key = {self._neighbour('OLD', newer=False)};"
        )
        # ... and a new one goes between its two neighbours, whichever was written first.
        insert = (
            f"INSERT OR REPLACE INTO {links} (key, newer) "
            f"VALUES (NEW.{key}, {self._neighbour('NEW', newer=True)}); "
            f"UPDATE {links} SET newer = NEW.{key} "
            f"WHERE key = {self._neighbour('NEW', newer=False)};"
        )
        yield (
            f"CREATE TABLE IF NOT EXISTS {links} (key PRIMARY KEY NOT NULL, newer) WITHOUT ROWID"
        )
        yield (
            f"CREATE INDEX IF NOT EXISTS {_quoted(f'{self._name}_links_current')} "
            f"ON {links} (key) WHERE newer IS NULL"
        )
        yield (
            f"CREATE INDEX IF NOT EXISTS {_quoted(f'{self._name}_links_order')} "
            f"ON {self._table} ({columns})"
        )
        for event, body in (
            ("INSERT", insert),
            ("DELETE", remove),
            (f"UPDATE OF {columns}", f"{remove} {insert}"),
        ):
            name = _quoted(f"{self._name}_links_{event.split()[0].lower()}")
            yield (
                f"CREATE TRIGGER IF NOT EXISTS {name} AFTER {event} ON {self._table} "
                f"BEGIN {body} END"
            )

    def install(self) -> None:
        """Create table, indexes and triggers, and compute all links. All or nothing."""
        with _all_or_nothing(self._connection):
            for statement in self._statements():
                self._connection.execute(statement)
            self.rebuild()

    def rebuild(self) -> None:
        """Compute all links again, for rows that were written without the triggers."""
        with _all_or_nothing(self._connection):
            self._connection.execute(f"DELETE FROM {self._links}")
            self._connection.execute(
                f"INSERT INTO {self._links} (key, newer) SELECT {self._key}, "
                f"CASE WHEN {self._series} IS NOT NULL AND {self._version} IS NOT NULL THEN "
                f"lead({self._key}) OVER (PARTITION BY {self._series} "
                f"ORDER BY {self._version}, {self._key}) END FROM {self._table}"
            )

    def newer(self, key: Any) -> Any:
        """The key of the next version, or ``None`` for a current or unknown row."""
        row = self._connection.execute(
            f"SELECT l.newer FROM {self._links} AS l WHERE l.key = ?", (key,)
        ).fetchone()
        return row[0] if row else None

    def current(self, columns: Sequence[str]) -> list[Any]:
        """``columns`` of all rows without a newer version, sorted by key."""
        shown = ", ".join(f"t.{_quoted(name)}" for name in columns)
        return self._connection.execute(
            f"SELECT {shown} FROM {self._links} AS l "
            f"CROSS JOIN {self._table} AS t ON t.{self._key} = l.key "
            "WHERE l.newer IS NULL ORDER BY l.key"
        ).fetchall()
