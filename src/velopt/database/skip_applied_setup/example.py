"""Three starts of a program: the first, an ordinary one, and one after an index was lost."""

from __future__ import annotations

import sqlite3
from contextlib import closing

from velopt.database.skip_applied_setup import Always, SchemaDrift, ensure_schema

SETUP: list[str | Always] = [
    "CREATE TABLE IF NOT EXISTS book (id INTEGER PRIMARY KEY, title TEXT, year INTEGER)",
    "CREATE INDEX IF NOT EXISTS book_year ON book (year)",
    "INSERT OR IGNORE INTO book VALUES (1, 'The first one', 1999)",
    Always("PRAGMA foreign_keys = ON"),
]


def main() -> None:
    with closing(sqlite3.connect(":memory:")) as connection:
        print("first start:      ", ensure_schema(connection, SETUP))
        print("ordinary start:   ", ensure_schema(connection, SETUP))
        connection.execute("DROP INDEX book_year")
        print("an index was lost:", ensure_schema(connection, SETUP))
        connection.execute("ALTER TABLE book ADD COLUMN note TEXT")
        try:
            ensure_schema(connection, SETUP)
        except SchemaDrift as error:
            print("a table was altered:", error)


if __name__ == "__main__":
    main()
