"""Two queries with the same plan. One returns the titles, the other the documents as well."""

from __future__ import annotations

from velopt.database._postgres import scratch, unavailable


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return
    from velopt.database.full_cost_plan import baseline, explain_with_output

    with scratch() as db, db.connect() as connection:
        connection.execute("CREATE TABLE doc (id integer PRIMARY KEY, title text, body text)")
        connection.execute(
            "INSERT INTO doc SELECT n, 'title ' || n,"
            " (SELECT string_agg(md5((n * i)::text), ' ') FROM generate_series(1, 2000) i)"
            " FROM generate_series(1, 150) n"
        )
        titles = "SELECT id, title FROM doc WHERE id > %s"
        documents = "SELECT id, title, body FROM doc WHERE id > %s"
        for name, query in (("titles", titles), ("documents", documents)):
            usual = baseline.explain(connection, query, (10,))
            print(f"{name}: EXPLAIN ANALYZE says {usual['Execution Time']:.2f} ms")
            full = explain_with_output(connection, query, (10,))
            print(
                f"  with the output it is {full.run_ms:.2f} ms, {full.output_ms:.2f} ms of them"
                f" for writing out {full.output_bytes // 1024} kB (measured by the"
                f" {full.measured_by})"
            )


if __name__ == "__main__":
    main()
