"""The same table in two schemas, which here stand for two servers."""

from __future__ import annotations

import time

from velopt.database._postgres import Scratch, scratch, unavailable

CREATE = (
    "CREATE TABLE reading (id bigint PRIMARY KEY, place text, celsius numeric(5, 2), seen date,"
    " fahrenheit numeric GENERATED ALWAYS AS (celsius * 9 / 5 + 32) STORED)"
)


def show(here: Scratch, there: Scratch) -> None:
    from velopt.database.copy_pipe import TablesDiffer, baseline, pipe_table

    with here.connect() as source, there.connect() as target:
        source.execute(CREATE)
        target.execute(CREATE)
        source.execute(
            "INSERT INTO reading SELECT n, 'place ' || n % 50, n % 40 + 0.25,"
            " date '2024-01-01' + n % 365 FROM generate_series(1, 5000) n"
        )
        start = time.perf_counter()
        count = baseline.select_and_insert(
            source, target, "reading", ["id", "place", "celsius", "seen"]
        )
        print(f"select and insert: {count} rows in {(time.perf_counter() - start) * 1000:.0f} ms")
        target.execute("TRUNCATE reading")
        start = time.perf_counter()
        piped = pipe_table(source, target, "reading")
        print(f"pipe: {piped.rows} rows in {(time.perf_counter() - start) * 1000:.0f} ms")
        print("first row there:", target.execute("SELECT * FROM reading ORDER BY id").fetchone())

        target.execute("ALTER TABLE reading ALTER place TYPE varchar(20)")
        try:
            pipe_table(source, target, "reading")
        except TablesDiffer as error:
            print(f"refused: {error}")


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return
    with scratch() as here, scratch() as there:
        show(here, there)


if __name__ == "__main__":
    main()
