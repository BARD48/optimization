"""Load a table with three indexes both ways, then try rows that break the unique one."""

from __future__ import annotations

import random
import sqlite3
import time
from contextlib import closing

from velopt.database.index_after_load import NotUnique, baseline, load_then_index

SCHEMA = """
CREATE TABLE person (id INTEGER PRIMARY KEY, name TEXT, city TEXT, card INTEGER);
CREATE INDEX person_name ON person (name);
CREATE INDEX person_city ON person (city, name);
CREATE UNIQUE INDEX person_card ON person (card);
"""


def main() -> None:
    pick = random.Random(1)
    cards = pick.sample(range(10**9), 40_000)
    rows = [(f"name {pick.random()}", f"city {pick.randrange(99)}", card) for card in cards]
    columns = ["name", "city", "card"]
    for title, load in (("indexes in place", baseline.load), ("load, then index", load_then_index)):
        with closing(sqlite3.connect(":memory:")) as connection:
            connection.executescript(SCHEMA)
            start = time.perf_counter()
            count = load(connection, "person", columns, rows)
            print(f"{title}: {count} rows in {(time.perf_counter() - start) * 1000:.0f} ms")
            if load is load_then_index:
                try:
                    load_then_index(connection, "person", columns, [rows[0]])
                except NotUnique as error:
                    print(f"refused by {error.index}: {error.__cause__}")
                (left,) = connection.execute("SELECT count(*) FROM person").fetchone()
                listed = [row[1] for row in connection.execute("PRAGMA index_list(person)")]
                print(f"afterwards {left} rows and the indexes {sorted(listed)}")


if __name__ == "__main__":
    main()
