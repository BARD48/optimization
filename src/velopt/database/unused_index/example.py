"""Four indexes: one is used, one keeps values unique, one is new, and one can go."""

from __future__ import annotations

from datetime import timedelta

from velopt.database._postgres import scratch, unavailable


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return
    from velopt.database.unused_index import (
        NoVerdict,
        drop_with_restore,
        find_unused,
        read_usage,
    )

    with scratch() as db, db.connect() as connection:
        connection.execute("CREATE TABLE person (id integer, mail text UNIQUE, city text, age int)")
        connection.execute(
            "INSERT INTO person SELECT n, 'mail' || n, 'city ' || n % 500, n % 90"
            " FROM generate_series(1, 5000) n"
        )
        connection.execute("CREATE INDEX by_city ON person (city)")
        connection.execute("CREATE INDEX by_age ON person (age DESC) WHERE age > 17")
        first = read_usage(connection)

        # Some weeks pass. The application asks for cities, and somebody adds an index.
        connection.execute("ANALYZE person")
        connection.execute("SELECT count(*) FROM person WHERE city = 'city 7'")
        connection.execute("CREATE INDEX by_id ON person (id)")
        connection.execute("SELECT pg_stat_force_next_flush()")

        try:
            find_unused(connection, first)
        except NoVerdict as error:
            print(f"no verdict: {error}")
        findings = find_unused(connection, first, shortest_window=timedelta(0))
        for index in findings.unused:
            if index.name.startswith(db.name):
                print("would run:", drop_with_restore(connection, index))
                drop_with_restore(connection, index, keep=lambda script: print("way back:", script))
        mine = [name for name in findings.unknown if name.startswith(db.name)]
        print("too new to judge:", mine)


if __name__ == "__main__":
    main()
