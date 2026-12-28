"""A balance and the bookings behind it, read while somebody books."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from velopt.database.single_snapshot_reads import read_together

QUERIES = {
    "balance": "SELECT balance FROM account",
    "sum of bookings": "SELECT sum(amount) FROM bookings",
}


def main() -> None:
    with TemporaryDirectory() as folder:
        path = Path(folder) / "bank.db"
        with closing(sqlite3.connect(path)) as writer, closing(sqlite3.connect(path)) as reader:
            writer.execute("PRAGMA journal_mode = WAL")
            writer.execute("CREATE TABLE account (balance INTEGER)")
            writer.execute("CREATE TABLE bookings (amount INTEGER)")
            writer.execute("INSERT INTO account VALUES (0)")
            writer.commit()

            def book(statement: str) -> None:
                """Another program that commits a booking each time the reader starts a query."""
                if statement.startswith("SELECT"):
                    with writer:
                        writer.execute("INSERT INTO bookings VALUES (10)")
                        writer.execute("UPDATE account SET balance = balance + 10")

            reader.set_trace_callback(book)
            apart = {name: reader.execute(sql).fetchall() for name, sql in QUERIES.items()}
            print(f"one after the other: {apart}")
            print(f"together:            {read_together(reader, QUERIES)}")


if __name__ == "__main__":
    main()
