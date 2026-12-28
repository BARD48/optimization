"""Old writers keep setting the flag; the marker follows."""

from __future__ import annotations

import sqlite3
from contextlib import closing

from velopt.database.inverse_marker import MinorityFlag


def main() -> None:
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.execute("CREATE TABLE accounts (id INTEGER PRIMARY KEY, name TEXT, active)")
        connection.executemany(
            "INSERT INTO accounts (name, active) VALUES (?, 1)", ((f"a{n}",) for n in range(1, 999))
        )
        connection.execute("UPDATE accounts SET active = 0 WHERE id IN (5, 6)")
        flag = MinorityFlag(connection, "accounts", "id", "active")
        flag.install()
        print(f"not active at the start: {flag.rare(['name'])}")
        connection.execute("UPDATE accounts SET active = 1 WHERE id = 5")
        connection.execute("INSERT INTO accounts (name, active) VALUES ('blocked', 0)")
        print(f"after two writes:        {flag.rare(['name'])}")
        print(f"active: {len(flag.usual(['id']))}, markers out of step: {flag.mismatches()}")


if __name__ == "__main__":
    main()
