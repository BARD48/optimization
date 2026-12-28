"""What does it cost to close all open jobs? Measure it, and leave the jobs open."""

from __future__ import annotations

import sqlite3

from velopt.measurement.rolled_back_write import (
    CommitRefused,
    measure_rolled_back,
    sqlite_digest,
)


def jobs(count: int) -> sqlite3.Connection:
    """A table of jobs with a history that a trigger writes."""
    connection = sqlite3.connect(":memory:")
    connection.executescript(
        "CREATE TABLE job (id INTEGER PRIMARY KEY, state TEXT, owner INTEGER);"
        "CREATE INDEX job_state ON job (state, owner);"
        "CREATE TABLE history (job INTEGER, state TEXT);"
        "CREATE TRIGGER job_history AFTER UPDATE ON job"
        " BEGIN INSERT INTO history VALUES (new.id, new.state); END;"
    )
    connection.executemany(
        "INSERT INTO job VALUES (?, ?, ?)",
        ((n, "open" if n % 2 else "done", n % 50) for n in range(count)),
    )
    connection.commit()
    return connection


def close_open_jobs(connection: sqlite3.Connection) -> int:
    return connection.execute("UPDATE job SET state = 'done' WHERE state = 'open'").rowcount


def main() -> None:
    connection = jobs(5000)
    before = sqlite_digest(connection)
    cost = measure_rolled_back(connection, close_open_jobs, digest=sqlite_digest)
    print(f"jobs closed: {cost.result}, rows changed with history: {cost.rows_changed}")
    print(f"median of {len(cost.seconds)} runs: {cost.median * 1000:.1f} ms, without a commit")
    print("data unchanged:", sqlite_digest(connection) == before)

    def closes_and_commits(db: sqlite3.Connection) -> None:
        close_open_jobs(db)
        db.commit()

    try:
        measure_rolled_back(connection, closes_and_commits)
    except CommitRefused as error:
        print("stopped:", error)
    print("still unchanged:", sqlite_digest(connection) == before)
    connection.close()


if __name__ == "__main__":
    main()
