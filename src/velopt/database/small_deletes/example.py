"""Clean up a log while somebody else keeps writing to it."""

from __future__ import annotations

import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from velopt.database.small_deletes import delete_in_batches


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "log.db"
        with (
            closing(sqlite3.connect(path)) as cleaner,
            closing(sqlite3.connect(path, timeout=0)) as writer,
        ):
            cleaner.execute("PRAGMA journal_mode = WAL")
            cleaner.execute("CREATE TABLE events (id INTEGER PRIMARY KEY, day INTEGER)")
            cleaner.executemany(
                "INSERT INTO events (day) VALUES (?)", ((n % 10,) for n in range(5_000))
            )
            cleaner.commit()

            def after_batch(deleted: int) -> None:
                with writer:  # would fail at once if the cleaner still held the lock
                    writer.execute("INSERT INTO events (day) VALUES (99)")
                print(f"  {deleted:>5} rows deleted, another writer got in")

            total = delete_in_batches(
                cleaner, "events", "day < :day", {"day": 6}, size=1000, progress=after_batch
            )
            left = cleaner.execute("SELECT count(*) FROM events").fetchone()[0]
            print(f"deleted {total}, left {left} (three of them new)")


if __name__ == "__main__":
    main()
