"""An import of 5000 rows, one that is repeated, and one that breaks off."""

from __future__ import annotations

import time
from collections.abc import Iterator

from velopt.database._postgres import scratch, unavailable


def rows(count: int, broken: bool = False) -> Iterator[tuple[int, str, str]]:
    for number in range(count):
        if broken and number == count - 1:
            raise RuntimeError("the source of the rows failed")
        yield number, f"place {number % 97}", f"note {number}"


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return
    from velopt.database.disposable_staging import baseline, load_through_staging

    columns = ("id", "place", "note")
    with scratch() as db, db.connect() as connection:
        for table in ("usual", "visit"):
            connection.execute(
                f"CREATE TABLE {table} (id bigint PRIMARY KEY, place text, note text)"
            )
            connection.execute(f"CREATE INDEX ON {table} (place, id)")
        start = time.perf_counter()
        added = baseline.insert_rows(connection, "usual", columns, rows(5000), key=["id"])
        print(f"row by row: {added} added in {(time.perf_counter() - start) * 1000:.0f} ms")
        start = time.perf_counter()
        done = load_through_staging(connection, "visit", columns, rows(5000), key=["id"])
        print(f"staging: {done.added} added in {(time.perf_counter() - start) * 1000:.0f} ms")

        print("again, with 100 more:")
        print(load_through_staging(connection, "visit", columns, rows(5100), key=["id"]))
        try:
            load_through_staging(connection, "visit", columns, rows(9000, True), key=["id"])
        except RuntimeError as error:
            count = connection.execute("SELECT count(*) FROM visit").fetchone()
            print(f"{error}; the live table still has {count[0] if count else 0} rows")


if __name__ == "__main__":
    main()
