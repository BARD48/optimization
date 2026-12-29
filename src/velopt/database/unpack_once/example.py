"""A score with four terms over a long array, and the pages it reads for it."""

from __future__ import annotations

from typing import Any

from velopt.database._postgres import scratch, unavailable

SELECT = (
    "id, unpacked.words[1] + unpacked.words[2] + unpacked.words[3] + unpacked.words[4] AS score"
)


def long_value_pages(connection: Any) -> int:
    """Page visits in the table that holds the long values of ``doc``."""
    connection.execute("SELECT pg_stat_force_next_flush()")
    connection.execute("SELECT 1")
    row = connection.execute(
        "SELECT toast_blks_hit + toast_blks_read FROM pg_statio_user_tables"
        " WHERE relid = 'doc'::regclass"
    ).fetchone()
    return int(row[0])


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return

    from velopt.database.unpack_once import baseline, unpacked_rows

    with scratch() as db, db.connect() as connection:
        connection.execute(
            "CREATE TABLE doc AS SELECT d AS id,"
            " (SELECT array_agg((n * 7919 + d) % 100000) FROM generate_series(1, 5000) n) AS words"
            " FROM generate_series(1, 100) d"
        )
        results = []
        for label, run in (("every term", baseline.unpacked_rows), ("one copy", unpacked_rows)):
            before = long_value_pages(connection)
            results.append(
                run(connection, "doc", SELECT, copies={"words": "array"}, tail="ORDER BY id")
            )
            print(f"{label}: {long_value_pages(connection) - before} page visits for long values")
        print("same rows:", results[0] == results[1])


if __name__ == "__main__":
    main()
