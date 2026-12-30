"""Turn pages forwards and backwards while rows arrive."""

from __future__ import annotations

import sqlite3
from contextlib import closing

from velopt.database.keyset_pages import CursorError, fetch_page


def main() -> None:
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.execute("CREATE TABLE news (id INTEGER PRIMARY KEY, day INTEGER, title TEXT)")
        connection.executemany(
            "INSERT INTO news (day, title) VALUES (?, ?)", ((n // 2, f"news {n}") for n in range(9))
        )

        def page(cursor: str | None = None):  # type: ignore[no-untyped-def]
            return fetch_page(
                connection,
                "news",
                ["title"],
                order_by="day",
                key="id",
                size=3,
                descending=True,
                cursor=cursor,
            )

        first = page()
        print(f"first page:  {[title for (title,) in first.rows]}")
        connection.execute("INSERT INTO news (day, title) VALUES (99, 'just in')")
        second = page(first.next)
        print(f"second page: {[title for (title,) in second.rows]} (nothing shifted)")
        back = page(second.previous)
        print(f"and back:    {[title for (title,) in back.rows]}")
        print(f"the way to the new row is open: {back.previous is not None}")
        try:
            fetch_page(
                connection, "news", ["title"], order_by="id", key="id", size=3, cursor=first.next
            )
        except CursorError as error:
            print(f"cursor used elsewhere: {error}")


if __name__ == "__main__":
    main()
