"""A stock list: a delivery, a move between two shelves, and the total after each."""

from __future__ import annotations

import sqlite3
from contextlib import closing

from velopt.database.rollup_levels import (
    Rollup,
    baseline,
    create_rollup,
    rollup_total,
    touch_parents,
)

STOCK = Rollup(items="stock", parent="shelf", amount="pieces", sums="shelf_sums")


def main() -> None:
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.execute(
            "CREATE TABLE stock (id INTEGER PRIMARY KEY, shelf TEXT, pieces INTEGER)"
        )
        connection.executemany(
            "INSERT INTO stock (shelf, pieces) VALUES (?, ?)",
            ((f"shelf {n % 40:02}", n % 7) for n in range(20_000)),
        )
        connection.commit()
        create_rollup(connection, STOCK)
        print(f"start:    {rollup_total(connection, STOCK)}")

        with connection:
            connection.execute("INSERT INTO stock (shelf, pieces) VALUES ('shelf 03', 500)")
            touch_parents(connection, STOCK, ["shelf 03"])
        print(f"delivery: {rollup_total(connection, STOCK)}")

        with connection:
            connection.execute("UPDATE stock SET shelf = 'shelf 41' WHERE id = 1")
            touched = touch_parents(connection, STOCK, ["shelf 00", "shelf 41"])
        print(f"move:     {rollup_total(connection, STOCK)}, shelves recomputed: {touched}")
        print(f"recount:  {baseline.full_total(connection, STOCK)}")


if __name__ == "__main__":
    main()
