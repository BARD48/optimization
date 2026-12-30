"""The best five of many equal scores, before and after an index is dropped."""

from __future__ import annotations

import sqlite3
from contextlib import closing

from velopt.database.reproducible_cap import baseline, stable_limit


def main() -> None:
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.execute("CREATE TABLE player (id INTEGER PRIMARY KEY, team TEXT, score INTEGER)")
        connection.executemany(
            "INSERT INTO player (team, score) VALUES (?, ?)",
            ((("red", "blue")[n % 2], n % 9) for n in range(2_000)),
        )
        connection.execute("CREATE INDEX player_team ON player (team, score)")
        for moment in ("with the index", "after DROP INDEX"):
            print(moment)
            for name, read in (("plain limit", baseline.plain_limit), ("unique key", stable_limit)):
                best = read(
                    *(connection, "player", 5),
                    order=["-score"],
                    columns=["id"],
                    where="team = ?",
                    parameters=("red",),
                )
                print(f"  {name:<12} players {[number for (number,) in best]}")
            connection.execute("DROP INDEX IF EXISTS player_team")


if __name__ == "__main__":
    main()
