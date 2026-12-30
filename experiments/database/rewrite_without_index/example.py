"""Would the rewritten statement help on this table, as it is now?"""

from __future__ import annotations

import sqlite3
from contextlib import closing

from experiments.database.rewrite_without_index import count_each, whole_table_reads

QUESTIONS = {"open": "state = 'open'", "late": "due < 10", "free": "owner IS NULL"}


def main() -> None:
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.execute("CREATE TABLE cases (state TEXT, due INTEGER, owner TEXT)")
        connection.executemany(
            "INSERT INTO cases VALUES (?, ?, ?)",
            [("open", 5, None), ("open", 50, "ada"), ("closed", 7, "bob")],
        )
        print(f"counts: {count_each(connection, 'cases', QUESTIONS)}")
        reads = whole_table_reads(connection, "cases", QUESTIONS)
        print(f"without indexes the table is read {reads} times, one pass reads it once")
        for column in ("state", "due", "owner"):
            connection.execute(f"CREATE INDEX cases_{column} ON cases ({column})")
        reads = whole_table_reads(connection, "cases", QUESTIONS)
        print(f"with indexes it is read {reads} times")


if __name__ == "__main__":
    main()
