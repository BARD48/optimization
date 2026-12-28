"""The numbers of an overview page, counted both ways."""

from __future__ import annotations

import sqlite3
import time
from contextlib import closing

from velopt.database.split_counts import baseline, count_each

QUESTIONS = {
    "open": "state = 'open'",
    "late": "state = 'open' AND due < :today",
    "unassigned": "owner IS NULL",
}


def main() -> None:
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.execute(
            "CREATE TABLE cases (id INTEGER PRIMARY KEY, body TEXT, state TEXT, due INTEGER, owner)"
        )
        connection.executemany(
            "INSERT INTO cases (body, state, due, owner) VALUES (?, ?, ?, ?)",
            (
                ("text " * 200, "open" if n % 9 == 0 else "closed", n % 365, n % 40 or None)
                for n in range(15_000)
            ),
        )
        connection.execute("CREATE INDEX cases_state ON cases (state, due)")
        connection.execute("CREATE INDEX cases_owner ON cases (owner)")
        for name, count in (("one pass", baseline.count_each), ("own index", count_each)):
            start = time.perf_counter()
            answer = count(connection, "cases", QUESTIONS, {"today": 100})
            print(f"{name:<10} {answer} in {(time.perf_counter() - start) * 1000:.2f} ms")


if __name__ == "__main__":
    main()
