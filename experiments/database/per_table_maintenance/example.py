"""Many updates with a cleaning at a fifth, and at a fiftieth, of dead rows."""

from __future__ import annotations

from typing import Any

from velopt.database._postgres import scratch, unavailable

ROWS = 5000


def churn(connection: Any, due_at: float) -> int:
    """Update rows, and clean when the server would. Returns how often that was."""
    dead = cleanings = 0
    for step in range(60):
        connection.execute(
            "UPDATE visit SET place = place + 1 WHERE id %% 60 = %s", (step * 7 % 60,)
        )
        dead += ROWS // 60
        if dead > due_at:
            connection.execute("VACUUM visit")
            dead, cleanings = 0, cleanings + 1
    return cleanings


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return
    from experiments.database.per_table_maintenance import (
        baseline,
        compare_with_twin,
        set_upkeep,
        upkeep_factor,
    )

    print(f"by default the server cleans at {baseline.due_at(ROWS):.0f} dead rows")
    for factor in (None, upkeep_factor(ROWS, dead_per_hour=100)):
        with scratch() as db, db.connect() as connection:
            connection.execute(
                "CREATE TABLE visit (id integer PRIMARY KEY, place integer, note text)"
                " WITH (autovacuum_enabled = off)"  # the example cleans at the right moment itself
            )
            connection.execute("CREATE INDEX ON visit (place)")
            connection.execute(
                "INSERT INTO visit SELECT n, n, repeat('x', 100)"
                " FROM generate_series(1, %s::int) n",
                (ROWS,),
            )
            connection.execute("VACUUM ANALYZE visit")
            upkeep = set_upkeep(connection, "visit", factor)
            cleanings = churn(connection, upkeep.due_at)
            found = compare_with_twin(connection, "visit")
            print(
                f"factor {upkeep.factor:g}: cleaned {cleanings:2} times,"
                f" {found.bytes // 1024} kB, a new one {found.twin_bytes // 1024} kB,"
                f" {found.bloat:.0%} could be saved"
            )


if __name__ == "__main__":
    main()
