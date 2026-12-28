"""Walk a table both ways and look at the most memory Python held on the way."""

from __future__ import annotations

import sqlite3
import tracemalloc
from collections.abc import Callable
from contextlib import closing
from typing import Any

from velopt.database.batched_cursor import baseline, iter_batches


def _peak(batches: Callable[..., Any], connection: sqlite3.Connection) -> tuple[int, int]:
    tracemalloc.start()
    try:
        total = 0
        for batch in batches(connection, "SELECT id, note FROM entries ORDER BY id", size=500):
            total += sum(len(note) for _, note in batch)
        return total, tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def main() -> None:
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.execute("CREATE TABLE entries (id INTEGER PRIMARY KEY, note TEXT)")
        connection.executemany(
            "INSERT INTO entries (note) VALUES (?)", ((f"entry {n} " * 20,) for n in range(20_000))
        )
        for name, batches in (("all at once", baseline.iter_batches), ("batches", iter_batches)):
            total, peak = _peak(batches, connection)
            print(f"{name:<12} read {total:,} characters, peak {peak / 2**20:6.2f} MiB")


if __name__ == "__main__":
    main()
