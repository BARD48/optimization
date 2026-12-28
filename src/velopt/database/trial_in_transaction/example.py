"""Would an index change the plan? Ask the database, and leave it as it was."""

from __future__ import annotations

import warnings
from typing import NoReturn

from velopt.database._postgres import scratch, unavailable
from velopt.database.trial_in_transaction import LocksHeldWarning, TrialRefused, trial_change

QUERY = "SELECT id FROM job WHERE owner = 7"


def plan(session: object) -> str:
    rows = session.execute(f"EXPLAIN (COSTS OFF) {QUERY}").fetchall()  # type: ignore[attr-defined]
    return rows[0][0].strip()


def _no_connection() -> NoReturn:
    raise AssertionError("the statement is refused before a connection is asked for")


def main() -> None:
    try:
        trial_change(_no_connection, ["CREATE INDEX CONCURRENTLY i ON job (owner)"], plan)
    except TrialRefused as error:
        print("refused:", error)
    reason = unavailable()
    if reason:
        print(f"nothing else to show without a database: {reason}")
        return
    with scratch() as place, place.connect() as connection:
        connection.execute(
            "CREATE TABLE job AS SELECT n AS id, n % 500 AS owner FROM generate_series(1, 20000) n"
        )
        connection.execute("ANALYZE job")
        print("now:            ", plan(connection))
        with warnings.catch_warnings(record=True) as warned:
            warnings.simplefilter("always", LocksHeldWarning)
            trial = trial_change(place.connect, ["CREATE INDEX job_owner ON job (owner)"], plan)
        print("with the index: ", trial.result)
        print("warning:", warned[0].message if warned else "none")
        print("afterwards:     ", plan(connection))


if __name__ == "__main__":
    main()
