"""Versions that arrive in the wrong order."""

from __future__ import annotations

import sqlite3
from contextlib import closing

from velopt.database.precompute_on_write import VersionLinks


def main() -> None:
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.execute("CREATE TABLE rules (id INTEGER PRIMARY KEY, title TEXT, year INTEGER)")
        links = VersionLinks(connection, "rules", key="id", series="title", version="year")
        links.install()
        for title, year in (("parking", 2019), ("parking", 2024), ("library", 2020)):
            connection.execute("INSERT INTO rules (title, year) VALUES (?, ?)", (title, year))
        print(f"current: {links.current(['title', 'year'])}")
        print(f"parking 2019 is followed by row {links.newer(1)}")
        connection.execute("INSERT INTO rules (title, year) VALUES ('parking', 2021)")
        print(f"after 2021 was found in a drawer: by row {links.newer(1)}")
        connection.execute("DELETE FROM rules WHERE year = 2024")
        print(f"after 2024 was withdrawn: {links.current(['title', 'year'])}")


if __name__ == "__main__":
    main()
