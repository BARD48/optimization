"""Four processes keep one table of totals up to date."""

from __future__ import annotations

import sqlite3
from contextlib import closing

from velopt.database.dirty_refresh import RefreshGate


def main() -> None:
    now = 0.0
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.execute("CREATE TABLE sales (amount INTEGER)")
        gates = [RefreshGate(connection, "totals", 30, clock=lambda: now) for _ in range(4)]
        gates[0].create()

        def ask_all() -> int:
            return sum(gate.refresh(lambda: None) for gate in gates)

        print(f"after the start:       {ask_all()} of 4 refreshed")
        now = 60.0
        print(f"nothing changed:       {ask_all()} of 4 refreshed")
        connection.execute("INSERT INTO sales VALUES (5)")
        gates[0].mark()
        connection.commit()
        print(f"after a sale:          {ask_all()} of 4 refreshed")
        gates[0].mark()
        connection.commit()
        print(f"a sale right after it: {ask_all()} of 4 refreshed, it is too early")
        now = 90.0
        print(f"half a minute later:   {ask_all()} of 4 refreshed")


if __name__ == "__main__":
    main()
