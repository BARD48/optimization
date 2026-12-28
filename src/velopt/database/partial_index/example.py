"""Find failed jobs among many finished ones, before and after the partial index."""

from __future__ import annotations

import sqlite3
from contextlib import closing

from velopt.database.partial_index import NotSelective, ensure_partial_index
from velopt.database.partial_index.baseline import rare_rows


def _steps(connection: sqlite3.Connection) -> tuple[int, int]:
    """Rows found, and the work in thousands of steps of SQLite's virtual machine."""
    ticks = 0

    def tick() -> int:
        nonlocal ticks
        ticks += 1
        return 0

    connection.set_progress_handler(tick, 100)
    found = rare_rows(connection, "jobs", ("created", "id"), "state = 'failed'")
    connection.set_progress_handler(None, 0)
    return len(found), ticks * 100


def main() -> None:
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.execute(
            "CREATE TABLE jobs (id INTEGER PRIMARY KEY, created INTEGER, state TEXT, payload TEXT)"
        )
        connection.executemany(
            "INSERT INTO jobs (created, state, payload) VALUES (?, ?, ?)",
            ((n * 7 % 9973, "failed" if n % 500 == 0 else "done", "x" * 500) for n in range(9_000)),
        )
        print("no index:      {} rows, about {:>7,} steps".format(*_steps(connection)))
        index = ensure_partial_index(connection, "jobs", ("created", "id"), "state = 'failed'")
        print("partial index: {} rows, about {:>7,} steps".format(*_steps(connection)))
        print(f"index: {index.name}, for queries that say: {index.condition}")
        try:
            ensure_partial_index(connection, "jobs", ("created",), "state = 'done'")
        except NotSelective as refusal:
            print(f"refused: {refusal}")


if __name__ == "__main__":
    main()
