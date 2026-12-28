"""Save an edited shopping list and see what is written."""

from __future__ import annotations

import sqlite3
from contextlib import closing

from velopt.database.diff_write import baseline, sync_children

BEFORE = [("milk", 1), ("bread", 2), ("tea", 1), ("rice", 1)]
AFTER = [("milk", 1), ("bread", 3), ("tea", 1), ("soap", 1)]


def main() -> None:
    for name, sync in (("replace all", baseline.sync_children), ("differences", sync_children)):
        with closing(sqlite3.connect(":memory:")) as connection:
            connection.execute(
                "CREATE TABLE lines (list INTEGER, item TEXT, amount INTEGER, place INTEGER, "
                "PRIMARY KEY (list, item))"
            )
            columns = ("item", "amount")
            sync(connection, "lines", "list", 7, columns, BEFORE, order_column="place")
            changes = sync(connection, "lines", "list", 7, columns, AFTER, order_column="place")
            rows = connection.execute("SELECT item, amount FROM lines ORDER BY place").fetchall()
            print(f"{name}: {changes}")
            print(f"  as wanted: {rows == AFTER}")


if __name__ == "__main__":
    main()
