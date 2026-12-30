"""Orders and messages of one database as one feed, newest first."""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from contextlib import closing
from typing import Any

from velopt.database.merged_feed import FeedSource, MergedFeed, SourceUnavailable


def table_source(connection: sqlite3.Connection, table: str) -> FeedSource:
    """Keyset condition and filter for a table ``(id, at, owner, note)``."""

    def fetch(
        filters: Mapping[str, Any], after: tuple[Any, Any] | None, limit: int, descending: bool
    ) -> list[tuple[Any, Any, Any]]:
        way, further = ("DESC", "<") if descending else ("ASC", ">")
        conditions, values = ["1 = 1"], []
        if "owner" in filters:
            conditions.append("owner = ?")
            values.append(filters["owner"])
        if after is not None:
            conditions.append(f"(at, id) {further} (?, ?)")
            values.extend(after)
        return connection.execute(
            f"SELECT at, id, note FROM {table} WHERE {' AND '.join(conditions)} "
            f"ORDER BY at {way}, id {way} LIMIT ?",
            (*values, limit),
        ).fetchall()

    return FeedSource(fetch)


def main() -> None:
    with closing(sqlite3.connect(":memory:")) as connection:
        for table, hours in (("orders", (9, 11, 12, 15)), ("messages", (10, 12, 14))):
            connection.execute(
                f"CREATE TABLE {table} (id INTEGER PRIMARY KEY, at INTEGER, owner TEXT, note TEXT)"
            )
            connection.executemany(
                f"INSERT INTO {table} (at, owner, note) VALUES (?, 'ada', ?)",
                [(hour, f"{table[:-1]} at {hour}") for hour in hours],
            )

        down = [True]

        def calls(filters: Any, after: Any, limit: int, descending: bool) -> list[Any]:
            if down.pop() if down else False:
                raise SourceUnavailable
            return []

        feed = MergedFeed(
            {
                "orders": table_source(connection, "orders"),
                "messages": table_source(connection, "messages"),
                "calls": FeedSource(calls),
            }
        )
        token = None
        while True:
            page = feed.page({"owner": "ada"}, size=3, token=token)
            shown = ", ".join(entry.value for entry in page.entries)
            print(shown + ("" if page.complete else f"  (without {', '.join(page.missing)})"))
            if page.next is None:
                return
            token = page.next


if __name__ == "__main__":
    main()
