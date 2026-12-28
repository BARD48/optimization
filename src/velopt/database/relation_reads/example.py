"""A small table is asked often. A large one is read once, and all of it from below."""

from __future__ import annotations

from velopt.database._postgres import scratch, unavailable


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return
    from velopt.database.relation_reads import baseline, read_counters, read_shares

    with scratch() as db, db.connect() as connection:
        connection.execute("CREATE TABLE setting AS SELECT n AS id FROM generate_series(1, 200) n")
        connection.execute(
            "CREATE TABLE history AS SELECT n AS id, md5(n::text) AS note"
            " FROM generate_series(1, 30000) n"
        )
        connection.execute("VACUUM FULL history")  # writes a new file, past the server's memory
        connection.execute("SELECT pg_stat_force_next_flush()")
        connection.execute("SELECT 1")

        first = read_counters(connection)
        for _ in range(200):
            connection.execute("SELECT count(*) FROM setting")
        connection.execute("SELECT count(*) FROM history")
        connection.execute("SELECT pg_stat_force_next_flush()")
        connection.execute("SELECT 1")

        print(f"hit ratio of the database: {baseline.hit_ratio(connection):.3f}")
        for one in read_shares(connection, first).relations:
            if one.name.startswith(db.name):
                print(
                    f"{one.name.partition('.')[2]:10} {one.kind} of {one.bytes // 1024:5} kB:"
                    f" read {one.times_read:.2f} times over, {one.from_memory:.0%} from memory"
                )


if __name__ == "__main__":
    main()
