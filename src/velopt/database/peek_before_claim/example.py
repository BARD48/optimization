"""Twelve ticks of a poller, two jobs."""

from __future__ import annotations

import sqlite3
import tempfile
from pathlib import Path

from velopt.database.peek_before_claim import PollingClaimer
from velopt.database.peek_before_claim.benchmark import CLAIM, READY, TABLE, Counting


def main() -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        path = Path(folder, "jobs.db")
        setup = sqlite3.connect(path)
        setup.executescript(TABLE)
        setup.execute("INSERT INTO job (id, run_at, priority) VALUES (1, 3, 0), (2, 8, 0)")
        setup.commit()
        setup.close()

        now = 0
        opened: list[sqlite3.Connection] = []

        def connect() -> sqlite3.Connection:
            opened.append(sqlite3.connect(path, factory=Counting))
            return opened[-1]

        Counting.claims = 0
        poller = PollingClaimer(
            connect,
            table="job",
            ready=READY,
            claim=CLAIM,
            parameters=lambda: {"now": now},
            shortest_pause=0.2,
            longest_pause=1.6,
        )
        for now in range(12):
            job = poller.tick()
            found = f"job {job[0]}" if job else "nothing"
            print(f"tick {now:>2}: {found:<8} next tick in {poller.pause:g} s")
        poller.close()
        print(f"12 ticks: {len(opened)} connection, {Counting.claims} claiming statements")


if __name__ == "__main__":
    main()
