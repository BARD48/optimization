"""A search function that builds its query, and what it really asks the database."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from typing import Any

from velopt.database.capture_statements import record_statements


def search(connection: Any, *, state: str, name: str | None = None) -> list[Any]:
    """Real code: the statement depends on the arguments."""
    sql, values = "SELECT id FROM task WHERE state = ?", [state]
    if name is not None:
        sql += " AND lower(name) = ?"
        values.append(name.lower())
    found = connection.execute(sql + " ORDER BY id", values).fetchall()
    with connection:
        connection.execute("INSERT INTO search_log (hits) VALUES (?)", (len(found),))
    return found


def main() -> None:
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.execute("CREATE TABLE task (id INTEGER PRIMARY KEY, state TEXT, name TEXT)")
        connection.execute("CREATE INDEX task_name ON task (name)")
        connection.execute("CREATE TABLE search_log (hits INTEGER)")
        for statement in record_statements(
            connection, lambda stand_in: search(stand_in, state="open", name="Ada")
        ):
            print(statement)
            if any(step.is_full_scan for step in statement.plan):
                print("  ^ reads the whole table: the index is on name, not on lower(name)")
        (logged,) = connection.execute("SELECT count(*) FROM search_log").fetchone()
        print(f"rows written by the search: {logged}")


if __name__ == "__main__":
    main()
