"""Load the same rows both ways, then show what a bad row does."""

from __future__ import annotations

import sqlite3
import tempfile
import time
from contextlib import closing
from pathlib import Path

from velopt.database.batch_insert import InsertError, baseline, insert_many

ROWS = [(number, f"item {number}") for number in range(300)]


def main() -> None:
    with (
        tempfile.TemporaryDirectory() as folder,
        closing(sqlite3.connect(Path(folder) / "items.db")) as connection,
    ):
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA synchronous = NORMAL")
        connection.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT NOT NULL)")
        for name, insert in (
            ("a commit per row", baseline.insert_many),
            ("one commit", insert_many),
        ):
            start = time.perf_counter()
            count = insert(connection, "items", ("id", "name"), ROWS)
            taken = time.perf_counter() - start
            print(f"{name:<17} {count} rows in {taken * 1000:6.1f} ms")
            connection.execute("DELETE FROM items")
            connection.commit()
        try:
            insert_many(connection, "items", ("id", "name"), [(1, "good"), (2, None)])
        except InsertError as error:
            left = connection.execute("SELECT count(*) FROM items").fetchone()[0]
            print(f"refused: {error}; rows left behind: {left}")


if __name__ == "__main__":
    main()
