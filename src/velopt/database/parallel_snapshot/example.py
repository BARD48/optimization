"""Money moves between two tables while both are being exported."""

from __future__ import annotations

import io
import threading
from collections.abc import Iterator
from contextlib import contextmanager

from velopt.database._postgres import scratch, unavailable


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return

    from velopt.database.parallel_snapshot import export_tables

    with scratch() as db, db.connect() as writer:
        for table in ("giro", "savings"):
            writer.execute(
                f"CREATE TABLE {table} AS SELECT n AS id, 100 AS amount"
                " FROM generate_series(1, 2000) n"
            )
        exported: dict[str, bytes] = {}
        one_writer = threading.Lock()

        @contextmanager
        def sink(table: str) -> Iterator[io.BytesIO]:
            with one_writer, writer.transaction():  # somebody works while the export runs
                writer.execute("UPDATE giro SET amount = amount - 40")
                writer.execute("UPDATE savings SET amount = amount + 40")
            with io.BytesIO() as out:
                yield out
                exported[table] = out.getvalue()

        rows = export_tables(db.connect, ["giro", "savings"], sink, readers=2)
        print("rows exported:", rows)
        for table, data in sorted(exported.items()):
            amounts = {line.split(b"\t")[1].decode() for line in data.splitlines()}
            now = writer.execute(f"SELECT max(amount) FROM {table}").fetchall()[0][0]
            print(f"{table:8} every amount in the export: {', '.join(amounts)}   now: {now}")


if __name__ == "__main__":
    main()
