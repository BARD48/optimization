"""Plans of a program's queries: from copies typed into a notebook, and from the program itself."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.capture_statements import baseline, optimized

BY_STATE = "SELECT id, name FROM task WHERE state = ? ORDER BY id"
BY_NAME = "SELECT id FROM task WHERE name = ?"
LATE = "SELECT id FROM task WHERE due < ? AND state <> 'done' ORDER BY due LIMIT 20"
SENT = (BY_STATE, BY_NAME, LATE)

#: What somebody pasted a while ago. The last one was written before the program left out what is
#: done.
PASTED = (
    "SELECT id, name FROM task WHERE state = 'open' ORDER BY id",
    "SELECT id FROM task WHERE name = 'name 5'",
    "SELECT id FROM task WHERE due < 50 ORDER BY due LIMIT 20",
)


class Plans(NamedTuple):
    details: list[list[str]]
    as_sent: int
    rows_left: int


def program(connection: Any) -> None:
    connection.execute(BY_STATE, ("open",)).fetchall()
    connection.execute(BY_NAME, ("name 5",)).fetchall()
    connection.execute(LATE, (50,)).fetchall()


def _open(rows: int) -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    connection.execute(
        "CREATE TABLE task (id INTEGER PRIMARY KEY, name TEXT, state TEXT, due INTEGER)"
    )
    connection.executemany(
        "INSERT INTO task (name, state, due) VALUES (?, ?, ?)",
        ((f"name {n}", "open" if n % 9 == 0 else "done", n % 365) for n in range(rows)),
    )
    connection.execute("CREATE INDEX task_state ON task (state)")
    connection.execute("CREATE INDEX task_due ON task (due)")
    connection.commit()
    return connection


def _run(
    explain: Callable[[sqlite3.Connection], list[optimized.Captured]],
) -> Callable[[sqlite3.Connection], Plans]:
    def run(connection: sqlite3.Connection) -> Plans:
        explained = explain(connection)
        (rows,) = connection.execute("SELECT count(*) FROM task").fetchone()
        return Plans(
            [[step.detail for step in one.plan] for one in explained],
            sum(one.sql in SENT for one in explained),
            rows,
        )

    return run


SUITE = Suite(
    technique="database.capture_statements",
    variants=(
        Variant(
            "pasted copies",
            _run(lambda connection: baseline.explain_pasted(connection, PASTED)),
            _open,
            sqlite3.Connection.close,
        ),
        Variant(
            "captured",
            _run(lambda connection: optimized.record_statements(connection, program)),
            _open,
            sqlite3.Connection.close,
        ),
    ),
    datasets={"small": lambda: 2_000, "medium": lambda: 20_000, "large": lambda: 200_000},
    # The first two copies are still right; the third has fallen behind the program.
    equivalent=lambda a, b: a.details[:2] == b.details[:2] and a.rows_left == b.rows_left,
    observe=lambda plans: {"explained_as_sent": plans.as_sent},
    time_is_secondary=True,
    notes="capturing runs the program's queries as well, a pasted copy is only planned",
)
