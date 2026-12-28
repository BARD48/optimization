"""One careless user of a pool of one connection, and what the next user finds."""

from __future__ import annotations

import sqlite3

from velopt.database.clean_return import CleanPool, baseline


def connect() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:", check_same_thread=False)
    connection.execute("CREATE TABLE note (text)")
    return connection


def careless(connection: sqlite3.Connection) -> None:
    connection.row_factory = sqlite3.Row
    connection.execute("CREATE TEMP TABLE secret AS SELECT 'mine' AS text")
    connection.execute("INSERT INTO note VALUES ('never committed')")


def main() -> None:
    for name, pool in (
        ("trusting pool", baseline.TrustingPool(connect, 1)),
        ("clean pool", CleanPool(connect, 1)),
    ):
        with pool.connection() as connection:
            careless(connection)
        with pool.connection() as connection:
            row = connection.execute("SELECT count(*) FROM note").fetchone()
            temporary = connection.execute("SELECT count(*) FROM sqlite_temp_master").fetchone()
            print(name)
            print(f"  open transaction: {connection.in_transaction}, foreign rows: {row[0]}")
            print(f"  temporary tables: {temporary[0]}, a row is a {type(row).__name__}")
        with pool.connection() as connection:
            connection.execute("PRAGMA case_sensitive_like = 1")  # cannot be read, nor set back
        print(f"  thrown away: {pool.discarded}")
        pool.close()


if __name__ == "__main__":
    main()
