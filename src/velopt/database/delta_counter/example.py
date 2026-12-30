"""Count, fold, and fail in the middle of a fold."""

from __future__ import annotations

import sqlite3
from contextlib import closing

from velopt.database.delta_counter import DeltaCounter


def main() -> None:
    with closing(sqlite3.connect(":memory:")) as connection:
        likes = DeltaCounter(connection, "likes")
        likes.create()
        for _ in range(1000):
            likes.add("post 1")
        likes.add("post 1", -10)
        connection.commit()
        print(f"before the fold: {likes.value('post 1')}")
        print(f"folded changes:  {likes.fold()}")
        print(f"after the fold:  {likes.value('post 1')}")
        likes.add("post 1")
        connection.commit()
        connection.execute(
            "CREATE TRIGGER fail BEFORE DELETE ON likes_deltas "
            "BEGIN SELECT raise(ABORT, 'power cut'); END"
        )
        try:
            likes.fold()
        except sqlite3.Error as error:
            print(f"fold failed ({error}), the value is still {likes.value('post 1')}")


if __name__ == "__main__":
    main()
