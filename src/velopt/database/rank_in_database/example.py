"""The two best results of each player, one of whom has not played."""

from __future__ import annotations

import sqlite3
from contextlib import closing

from velopt.database.rank_in_database import top_per_group


def main() -> None:
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.execute(
            "CREATE TABLE games (id INTEGER PRIMARY KEY, player TEXT, points INTEGER, note TEXT)"
        )
        connection.executemany(
            "INSERT INTO games (player, points, note) VALUES (?, ?, ?)",
            [
                ("ada", 10, "first"),
                ("bo", 3, "rain"),
                ("ada", 30, "record"),
                ("ada", 10, "same again"),
                ("bo", None, "stopped"),
            ],
        )
        best = top_per_group(
            connection,
            "games",
            group="player",
            order_by="points",
            key="id",
            columns=("points", "note"),
            limit=2,
            groups=("ada", "bo", "cy"),
        )
    for player, rows in best.items():
        print(f"{player}: {rows}")


if __name__ == "__main__":
    main()
