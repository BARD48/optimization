"""The grouping key of both queries, read from the plan of the server."""

from __future__ import annotations

from typing import Any

from velopt.database._postgres import scratch, unavailable

ARGUMENTS: dict[str, Any] = {
    "key": "id",
    "child_key": "doc",
    "columns": ("id", "title", "body"),
    "aggregates": {"parts": ("count(c.doc)", "0"), "bytes": ("sum(c.bytes)", "0")},
}


def prepare(connection: Any, documents: int, *, declared: bool = False) -> None:
    """Documents with a long text each and ten parts. Without ``declared`` no key is declared."""
    connection.execute(
        "CREATE TABLE doc AS SELECT d AS id, 'document ' || d %% 7 AS title,"
        " repeat(md5((d %% 3)::text), 100) AS body FROM generate_series(1, %s::int) d",
        (documents,),
    )
    if declared:
        connection.execute("ALTER TABLE doc ADD PRIMARY KEY (id)")
    connection.execute(
        "CREATE TABLE part AS SELECT n %% %s::int + 1 AS doc, n %% 1000 AS bytes"
        " FROM generate_series(1, %s::int) n",
        (documents, documents * 10),
    )
    connection.execute("ANALYZE doc; ANALYZE part")


def grouping_keys(connection: Any, query: str, params: Any = None) -> list[str]:
    """The ``Group Key`` lines of the plan."""
    plan = connection.execute("EXPLAIN (COSTS OFF) " + query, params).fetchall()
    return [line.strip() for (line,) in plan if "Group Key" in line]


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return

    from velopt.database.group_by_key import aggregated_query, aggregated_rows, baseline

    with scratch() as db, db.connect() as connection:
        prepare(connection, 200)
        plain = (
            "SELECT p.id, p.title, p.body, count(c.doc) FROM doc p"
            " LEFT JOIN part c ON c.doc = p.id GROUP BY p.id, p.title, p.body"
        )
        print("group by everything:", grouping_keys(connection, plain))
        narrow = aggregated_query("doc", "part", **ARGUMENTS)
        print("children first:     ", grouping_keys(connection, narrow))
        rows = aggregated_rows(connection, "doc", "part", **ARGUMENTS)
        same = rows == baseline.aggregated_rows(connection, "doc", "part", **ARGUMENTS)
        print("same rows:", same)


if __name__ == "__main__":
    main()
