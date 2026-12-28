"""Orders whose line prices are stored as an array: the sum of each order, both ways."""

from __future__ import annotations

import json
import random
import sqlite3
import time
from contextlib import closing

from velopt.database.row_local_aggregation import baseline, sum_in_row


def main() -> None:
    pick = random.Random(1)
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.execute("CREATE TABLE purchase (code TEXT, customer TEXT, prices TEXT)")
        connection.executemany(
            "INSERT INTO purchase VALUES (?, ?, ?)",
            (
                (
                    f"order {pick.random():.12f}",
                    f"customer {number % 50}",
                    json.dumps([pick.randrange(100) for _ in range(20)]),
                )
                for number in range(4_000)
            ),
        )
        connection.execute("INSERT INTO purchase VALUES ('order empty', 'nobody', '[]')")
        for name, add in (("join + group", baseline.sum_by_grouping), ("in the row", sum_in_row)):
            start = time.perf_counter()
            rows = add(connection, "purchase", ["code", "customer"], "prices")
            seconds = time.perf_counter() - start
            total = sum(row[-1] or 0 for row in rows)
            print(f"{name:<13} {len(rows)} orders, {total} in all, {seconds * 1000:.0f} ms")
        empty = "code = 'order empty'"
        print(sum_in_row(connection, "purchase", ["code"], "prices", where=empty))


if __name__ == "__main__":
    main()
