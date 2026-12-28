"""A reader of two of three spaces, searched once by keys and once by condition."""

from __future__ import annotations

import sqlite3

from velopt.database.condition_not_keys import AccessCondition, baseline, check_parity


def documents(count: int, spaces: int = 3) -> sqlite3.Connection:
    """A table of documents, spread over the spaces, with an index for the condition."""
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE doc (id INTEGER PRIMARY KEY, scope TEXT, rank INTEGER)")
    connection.executemany(
        "INSERT INTO doc VALUES (?, ?, ?)",
        ((n, f"space-{n % spaces}", (n * 7919) % 100_003) for n in range(count)),
    )
    connection.execute("CREATE INDEX doc_scope ON doc (scope, rank, id)")
    connection.commit()
    return connection


def main() -> None:
    connection = documents(3000)
    scopes, excluded = {"space-0", "space-1"}, {0, 1}
    cut = baseline.search(connection, scopes, excluded, limit=3, cap=500)
    condition = AccessCondition(frozenset(scopes), frozenset(excluded))
    rows = condition.select(connection, "doc", ["id", "rank"], order_by="rank", limit=3)
    print("by keys, cut at 500:", cut.rows, f"after moving {cut.keys_moved} keys")
    print("by condition:       ", rows, f"after moving {len(scopes) + len(excluded)} values")
    everything = baseline.allowed_keys(connection, scopes, excluded, cap=10_000)
    report = check_parity(connection, "doc", condition, everything)
    print("condition and full expansion select the same keys:", report.equal)
    print("no scopes selects:", AccessCondition(frozenset()).clause("sqlite")[0])
    connection.close()


if __name__ == "__main__":
    main()
