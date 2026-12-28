"""Load rows from a generator, then try to load rows of which one is wrong."""

from __future__ import annotations

import time
from collections.abc import Iterator
from typing import Any

from velopt.database._postgres import Scratch, scratch, unavailable

COUNT = 2_000


def show(db: Scratch) -> None:
    from velopt.database.bulk_copy import baseline, copy_rows

    def rows() -> Iterator[tuple[Any, ...]]:
        for number in range(COUNT):
            yield number, f"item {number}", number / 7

    with db.connect() as connection:
        connection.execute("CREATE TABLE item (id bigint PRIMARY KEY, name text, score float8)")
        for title, load in (("executemany", baseline.insert_rows), ("copy", copy_rows)):
            connection.execute("TRUNCATE item")
            start = time.perf_counter()
            count = load(connection, "item", ["id", "name", "score"], rows())
            print(f"{title:<12} {count} rows in {(time.perf_counter() - start) * 1000:7.1f} ms")

        def one_is_wrong() -> Iterator[tuple[Any, ...]]:
            yield COUNT, "good", 1.0
            yield "not a number", "bad", 2.0

        try:
            copy_rows(connection, "item", ["id", "name", "score"], one_is_wrong())
        except TypeError as error:
            print(f"a wrong value: TypeError, {error.__notes__[0]}")
        stored = connection.execute("SELECT count(*) FROM item").fetchone()
        print(f"rows in the table: {stored[0] if stored else '?'}")


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return
    with scratch() as db:
        show(db)


if __name__ == "__main__":
    main()
