"""The busy column beside the table, seen through the view."""

from __future__ import annotations

import sqlite3
from contextlib import closing

from velopt.database.side_table import SideValues


def main() -> None:
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.execute("CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT, profile TEXT)")
        connection.execute("INSERT INTO people (name) VALUES ('Ada'), ('Bo'), ('Cy')")
        seen = SideValues(connection, "people", "id", "seen", default="never")
        seen.create()
        print(f"stored: {seen.set_many([(1, '09:00'), (2, '09:05'), (1, '09:10'), (99, '-')])}")
        for row in connection.execute(f"SELECT name, seen FROM {seen.view} ORDER BY id"):
            print("  {}: {}".format(*row))
        connection.execute("DELETE FROM people WHERE id = 1")
        left = connection.execute("SELECT count(*) FROM people_seen").fetchone()[0]
        print(f"values left after deleting Ada: {left}")


if __name__ == "__main__":
    main()
