"""A bulk insert that hits a duplicate, in the middle of a transaction."""

from __future__ import annotations

import sqlite3
from contextlib import closing

from velopt.database.savepoint_fallback import with_fallback

LABELS = ["red", "green", "red", "blue"]


def bulk(connection: sqlite3.Connection) -> str:
    connection.executemany("INSERT INTO labels VALUES (?)", ((label,) for label in LABELS))
    return "in bulk"


def one_by_one(connection: sqlite3.Connection) -> str:
    for label in LABELS:
        connection.execute("INSERT INTO labels VALUES (?) ON CONFLICT DO NOTHING", (label,))
    return "one by one"


def main() -> None:
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.execute("CREATE TABLE orders (name TEXT)")
        connection.execute("CREATE TABLE labels (name TEXT PRIMARY KEY)")
        connection.execute("INSERT INTO orders VALUES ('kept')")
        way = with_fallback(connection, bulk, one_by_one, on=sqlite3.IntegrityError)
        connection.commit()
        print(f"labels stored {way}: {connection.execute('SELECT name FROM labels').fetchall()}")
        print(f"work before it: {connection.execute('SELECT name FROM orders').fetchall()}")
        try:
            with_fallback(
                connection,
                lambda c: c.execute("INSERT INTO lables VALUES ('typing error')"),
                one_by_one,
                on=sqlite3.IntegrityError,
            )
        except sqlite3.OperationalError as error:
            print(f"another error is not hidden: {error}")


if __name__ == "__main__":
    main()
