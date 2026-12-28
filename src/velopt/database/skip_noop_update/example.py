"""The same import twice: what is written, and what a trigger sees."""

from __future__ import annotations

import sqlite3
from contextlib import closing

from velopt.database.skip_noop_update import baseline, update_changed


def main() -> None:
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.executescript("""
            CREATE TABLE articles (id INTEGER PRIMARY KEY, name TEXT, price REAL);
            CREATE TABLE history (article INTEGER, price REAL);
            CREATE TRIGGER keep AFTER UPDATE ON articles
                BEGIN INSERT INTO history VALUES (OLD.id, OLD.price); END;
            INSERT INTO articles VALUES (1, 'pen', 2.5), (2, 'ink', NULL), (3, 'cap', 9);
        """)
        incoming = [(1, "pen", 2.5), (2, "ink", 4), (3, "cap", None)]
        for name, update in (
            ("only changes, first import", update_changed),
            ("only changes, same import", update_changed),
            ("write all, same import", baseline.update_changed),
        ):
            rows = update(connection, "articles", "id", ("name", "price"), incoming)
            history = connection.execute("SELECT count(*) FROM history").fetchone()[0]
            print(f"{name:<27} {rows} rows written, {history} entries in the history so far")


if __name__ == "__main__":
    main()
