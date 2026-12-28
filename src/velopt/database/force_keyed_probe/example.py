"""The newest twenty documents somebody may see, and a query for which the planner is right."""

from __future__ import annotations

import time

from velopt.database._postgres import scratch, unavailable


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return
    from velopt.database.force_keyed_probe import baseline, hashed_relations, probe_by_key

    newest = (
        "SELECT id FROM document d WHERE public OR EXISTS"
        " (SELECT 1 FROM share s WHERE s.document = d.id AND s.level >= %s)"
        " ORDER BY id DESC LIMIT 20"
    )
    count = (
        "SELECT count(*) FROM document d WHERE public OR EXISTS"
        " (SELECT 1 FROM share s WHERE s.document = d.id AND s.level >= %s)"
    )
    with scratch() as db, db.connect() as connection:
        connection.execute("CREATE TABLE document (id integer PRIMARY KEY, public boolean)")
        connection.execute("CREATE TABLE share (document integer, person integer, level integer)")
        connection.execute(
            "INSERT INTO document SELECT n, n % 7 = 0 FROM generate_series(1, 9000) n"
        )
        connection.execute(
            "INSERT INTO share SELECT n % 9000 + 1, n, n % 4 FROM generate_series(1, 60000) n"
        )
        connection.execute("CREATE INDEX ON share (document, level)")
        connection.execute("ANALYZE document, share")
        for name, query in (("newest twenty", newest), ("count all", count)):
            print(f"{name}:")
            for keyed, run in ((False, baseline.run), (True, probe_by_key)):
                start = time.perf_counter()
                rows = run(connection, query, (2,))
                spent = (time.perf_counter() - start) * 1000
                hashed = hashed_relations(connection, query, (2,), keyed=keyed)
                print(f"  {'by key ' if keyed else 'default'} {spent:6.1f} ms", end="")
                print(f"  hashes {hashed}, {len(rows)} rows, first {rows[0]}")


if __name__ == "__main__":
    main()
