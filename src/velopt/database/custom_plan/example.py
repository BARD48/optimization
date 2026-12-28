"""The same prepared query for a common value and for a rare one."""

from __future__ import annotations

from velopt.database._postgres import scratch, unavailable

QUERY = "SELECT id FROM job WHERE status = %s ORDER BY id DESC LIMIT 10"


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return

    from velopt.database.custom_plan import baseline, run_with_plan

    with scratch() as db, db.connect() as connection:
        connection.execute(
            "CREATE TABLE job AS SELECT n AS id, repeat('x', 100) AS note,"
            " CASE WHEN n <= 8 THEN 'failed' ELSE 'done' END AS status"
            " FROM generate_series(1, 20000) n"
        )
        connection.execute("CREATE INDEX by_id ON job (id); CREATE INDEX by_status ON job (status)")
        connection.execute("ANALYZE job")
        for _ in range(12):  # a program that mostly asks for the common value
            baseline.run(connection, QUERY, ("done",))

        ((explain,),) = connection.execute(
            "SELECT format('EXPLAIN (COSTS OFF) EXECUTE %I(''failed'')', name)"
            " FROM pg_prepared_statements WHERE statement LIKE 'SELECT id FROM job%'"
        ).fetchall()
        print("the last failed jobs, plan chosen by the server:")
        for (line,) in connection.execute(explain):
            print("   ", line)
        print("the last failed jobs, planned for the value:")
        for (line,) in run_with_plan(connection, explain):
            print("   ", line)
        rows = run_with_plan(connection, QUERY, ("failed",))
        print("same rows:", rows == baseline.run(connection, QUERY, ("failed",)))


if __name__ == "__main__":
    main()
