"""New prices for a thousand products, two of which do not exist."""

from __future__ import annotations

import sqlite3
from contextlib import closing

from velopt.database.bulk_update import baseline, update_many


def main() -> None:
    new = [(number, number * 3, f"checked {number}") for number in range(1, 1001)]
    new += [(5001, 1, "x"), (5002, 2, "y")]
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.execute(
            "CREATE TABLE product (id INTEGER PRIMARY KEY, price INTEGER, note TEXT)"
        )
        connection.executemany("INSERT INTO product (price) VALUES (?)", [(0,)] * 2000)
        connection.commit()
        for name, update in (("one by one", baseline.update_each), ("joined", update_many)):
            done = update(connection, "product", "id", ["price", "note"], new)
            (total,) = connection.execute("SELECT sum(price) FROM product").fetchone()
            print(
                f"{name:<10} {done.updated} rows in {done.statements} statements,"
                f" not found: {done.missing}, sum of prices {total}"
            )
        try:
            update_many(connection, "product", "id", ["price"], [(7, 1), (8, 1), (7, 2)])
        except ValueError as error:
            print(f"refused: {error}")


if __name__ == "__main__":
    main()
