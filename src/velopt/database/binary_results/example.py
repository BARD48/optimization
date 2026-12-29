"""One megabyte of bytes in each format, and what the server sends for it."""

from __future__ import annotations

from velopt.database._postgres import scratch, unavailable


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return

    import psycopg

    from velopt.database.binary_results import baseline, fetch_binary
    from velopt.database.binary_results.relay import counted

    with (
        scratch() as db,
        counted(db.dsn) as relay,
        psycopg.connect(relay.dsn, autocommit=True) as connection,
    ):
        connection.execute(
            "CREATE TABLE blob AS SELECT decode(repeat('00ff', 524288), 'hex') AS data"
        )
        results = []
        for label, fetch in (("text", baseline.fetch_binary), ("binary", fetch_binary)):
            before = relay.received
            results.append(fetch(connection, "SELECT data FROM blob"))
            print(f"{label}: {relay.received - before} bytes received")
        print("same rows:", results[0] == results[1])


if __name__ == "__main__":
    main()
