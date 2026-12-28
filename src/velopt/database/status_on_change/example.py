"""Ten minutes of a worker that ticks every second, on a clock made by hand."""

from __future__ import annotations

import sqlite3
from contextlib import closing

from velopt.database.status_on_change import StatusWriter, baseline, is_silent


def main() -> None:
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.execute("CREATE TABLE worker (name TEXT PRIMARY KEY, state TEXT, at REAL)")
        now = 0.0

        def write(state: str) -> None:
            with connection:
                connection.execute(
                    "INSERT INTO worker VALUES ('w1', ?, ?) ON CONFLICT (name)"
                    " DO UPDATE SET state = excluded.state, at = excluded.at",
                    (state, now),
                )

        writer = StatusWriter(write, longest_silence=60, clock=lambda: now)
        for name, reporter in (("every tick", baseline.EveryTick(write)), ("on change", writer)):
            writes = 0
            for second in range(600):
                now = float(second)
                writes += reporter.report("busy" if 200 <= second < 230 else "idle")
            print(f"{name:<10} {writes} writes in {second + 1} ticks")

        (state, at) = connection.execute("SELECT state, at FROM worker").fetchone()
        print(f"the row says {state}, written at second {at:.0f}")
        for later in (630, 700):
            silent = is_silent(later - at, longest_silence=60, tick=1)
            print(f"at second {later}: {'nobody is there any more' if silent else 'alive'}")


if __name__ == "__main__":
    main()
