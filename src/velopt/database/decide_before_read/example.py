"""Move a test in front of the query, and prove that it is still the same test."""

from __future__ import annotations

import sqlite3
from contextlib import closing

from velopt.database.decide_before_read import first_disagreement, load_if_needed

ROLES = ("owner", "editor", "guest")


def late(*, role: str, detail: bool, archived: bool) -> bool:
    """How the old code decided, step by step, after it had read the rows."""
    if role == "guest":
        return False
    if archived and role != "owner":
        return False
    return detail


def early(*, role: str, detail: bool, archived: bool) -> bool:
    return detail and (role == "owner" or (role == "editor" and not archived))


def careless(*, role: str, detail: bool, archived: bool) -> bool:
    return detail and role != "guest"


def main() -> None:
    choices = {"role": ROLES, "detail": (True, False), "archived": (True, False)}
    print(f"careless early test differs for: {first_disagreement(careless, late, **choices)}")
    print(f"correct early test differs for:  {first_disagreement(early, late, **choices)}")
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.execute("CREATE TABLE history (id INTEGER PRIMARY KEY, event TEXT)")
        connection.execute("INSERT INTO history (event) VALUES ('created'), ('closed')")
        connection.set_trace_callback(lambda sql: print(f"  query: {sql}"))
        for role in ROLES:
            needed = early(role=role, detail=True, archived=True)
            print(f"{role}:")
            rows = load_if_needed(connection, "history", ["event"], needed=needed, order_by="id")
            print(f"  rows: {rows}")
        connection.set_trace_callback(None)


if __name__ == "__main__":
    main()
