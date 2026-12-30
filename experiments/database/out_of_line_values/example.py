"""The same rows, stored in three ways: pages for the small columns, and pages for everything."""

from __future__ import annotations

from typing import Any

from velopt.database._postgres import scratch, unavailable

NARROW = "SELECT sum(amount) FROM doc"
WIDE = "SELECT sum(hashtext(body)) FROM doc"


def pages(connection: Any, query: str) -> int:
    """How many pages the query visits, long values included."""
    row = connection.execute(f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {query}").fetchone()
    plan = row[0][0]["Plan"]
    return int(plan["Shared Hit Blocks"] + plan["Shared Read Blocks"])


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return
    from experiments.database.out_of_line_values import baseline, store_apart

    for words, size in ((200, "short texts"), (400, "middle texts"), (1200, "long texts")):
        print(size)
        for way in ("default", "apart", "apart, compressed"):
            with scratch() as db, db.connect() as connection:
                connection.execute("CREATE TABLE doc (id integer, amount integer, body text)")
                if way == "default":
                    baseline.store_as_the_server_likes(connection, "doc", "body")
                else:
                    store_apart(connection, "doc", "body", compressed="," in way)
                connection.execute(
                    "INSERT INTO doc SELECT n, n %% 100,"
                    " (SELECT string_agg('word' || (n * i) %% 997, ' ')"
                    " FROM generate_series(1, %s::int) i) FROM generate_series(1, 200) n",
                    (words,),
                )
                narrow, wide = pages(connection, NARROW), pages(connection, WIDE)
                print(f"  {way:18} small columns {narrow:4} pages, texts {wide:5} pages")


if __name__ == "__main__":
    main()
