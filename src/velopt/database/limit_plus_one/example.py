"""A search page that says honestly when it does not show everything."""

from __future__ import annotations

import sqlite3
from contextlib import closing

from velopt.database.limit_plus_one import fetch_capped


def main() -> None:
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.execute("CREATE TABLE cities (id INTEGER PRIMARY KEY, name TEXT)")
        connection.executemany(
            "INSERT INTO cities (name) VALUES (?)",
            [("Lisbon",), ("Antwerp",), ("Ancona",), ("Aarhus",)],
        )
        for start in ("A", "An", "B"):
            rows, more = fetch_capped(
                connection,
                "SELECT name FROM cities WHERE substr(name, 1, :size) = :start ORDER BY name",
                {"start": start, "size": len(start)},
                cap=2,
            )
            names = ", ".join(name for (name,) in rows) or "nothing"
            print(f"{start + '...':<6} {names}{', and more' if more else ''}")


if __name__ == "__main__":
    main()
