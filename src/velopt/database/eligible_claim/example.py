"""A printer with one place and many letters, and a plotter with room."""

from __future__ import annotations

import sqlite3
from contextlib import closing

from velopt.database.eligible_claim import (
    baseline,
    claim_if_free,
    create_resource_queue,
    end_resource_job,
)


def main() -> None:
    for name, claim in (("look afterwards", baseline.claim_then_look), ("if free", claim_if_free)):
        with closing(sqlite3.connect(":memory:")) as connection:
            create_resource_queue(connection)
            connection.execute("INSERT INTO shared_resource VALUES ('printer', 1), ('plotter', 2)")
            jobs = [("printer", f"letter {n}") for n in range(6)] + [("plotter", "map")]
            connection.executemany(
                "INSERT INTO resource_job (resource_name, payload) VALUES (?, ?)", jobs
            )
            connection.commit()
            started = [claim(connection) for _ in range(3)]
            print(name)
            print(f"  started: {[job.payload if job else None for job in started]}")
            waiting = "SELECT sum(attempts) FROM resource_job WHERE state = 'waiting'"
            print(f"  attempts of jobs that never ran: {connection.execute(waiting).fetchone()[0]}")
            if started[0]:
                end_resource_job(connection, started[0])
            following = claim(connection)
            print(f"  after the first one ended: {following.payload if following else None}")


if __name__ == "__main__":
    main()
