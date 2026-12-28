"""Two copies of a table with three differences that a row count would not show."""

from __future__ import annotations

import sqlite3
from contextlib import closing

from velopt.database.rows_digest import baseline, compare_tables, table_digest


def main() -> None:
    with (
        closing(sqlite3.connect(":memory:")) as source,
        closing(sqlite3.connect(":memory:")) as copy,
    ):
        for connection in (source, copy):
            connection.execute("CREATE TABLE entry (id INTEGER PRIMARY KEY, name TEXT, n)")
            connection.executemany(
                "INSERT INTO entry VALUES (?, ?, ?)",
                ((n, f"entry {n}", n % 7) for n in range(1, 10_001)),
            )
        copy.execute("UPDATE entry SET n = CAST(n AS TEXT) WHERE id = 4711")  # 0 and "0"
        copy.execute("UPDATE entry SET id = 20000 WHERE id = 77")  # a row that moved
        for connection in (source, copy):
            connection.commit()
            whole = table_digest(connection, "entry", "id", ["name", "n"])[0]
            print(f"{whole.rows} rows, digest {whole.digest[:16]}...")
        for name, compare in (("fetch all", baseline.compare_by_fetching), ("ranges", None)):
            found = (compare or compare_tables)(source, copy, "entry", "id", ["name", "n"])
            print(
                f"{name:<9} missing {found.missing}, extra {found.extra},"
                f" changed {found.changed}; rows sent: {found.rows_sent}"
            )


if __name__ == "__main__":
    main()
