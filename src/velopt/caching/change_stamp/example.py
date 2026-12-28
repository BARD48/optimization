"""Read a table three times, change it, and add a column nobody has declared."""

from __future__ import annotations

import sqlite3

from velopt.caching.change_stamp import StampedValue, UncoveredColumn, stamp_of


def main() -> None:
    database = sqlite3.connect(":memory:")
    try:
        database.execute("CREATE TABLE rule (id, version, text)")
        database.executemany("INSERT INTO rule VALUES (?, 1, ?)", [(1, "be kind"), (2, "be brief")])

        def stamp() -> str:
            columns = [c[0] for c in database.execute("SELECT * FROM rule LIMIT 0").description]
            rows = database.execute("SELECT id, version FROM rule")
            return stamp_of(rows, columns=columns, covered=("id", "version"), ignored=("text",))

        def load() -> tuple[str, list[str]]:
            before = stamp()  # first the stamp, then the rows
            return before, [row[0] for row in database.execute("SELECT text FROM rule ORDER BY id")]

        rules = StampedValue(stamp, load)
        for _ in range(3):
            rules.get()
        print(f"three reads without a change: {rules.loads} load")
        database.execute("UPDATE rule SET text = 'be clear', version = 2 WHERE id = 2")
        print(f"after a change: {rules.get()}, {rules.loads} loads")
        database.execute("ALTER TABLE rule ADD COLUMN language")
        try:
            rules.get()
        except UncoveredColumn as error:
            print(f"after a new column: {error}")
    finally:
        database.close()


if __name__ == "__main__":
    main()
