"""Equal arms that write to an SQLite database and read it: do they cost the same?"""

from __future__ import annotations

import sqlite3
import tempfile
from collections.abc import Mapping
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.measurement.arm_state_reset.baseline import run_back_to_back
from velopt.measurement.arm_state_reset.optimized import fresh_state


@dataclass(frozen=True)
class Plan:
    template: bytes  #: the database file every run of a variant begins with
    arms: int
    rows: int


@dataclass(frozen=True)
class Outcome:
    rows_read: tuple[int, ...]


def make_plan(rows: int, arms: int) -> Plan:
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "data.db"
        with closing(sqlite3.connect(file)) as connection, connection:
            connection.execute("CREATE TABLE event (id INTEGER PRIMARY KEY, note TEXT)")
            connection.executemany(
                "INSERT INTO event (note) VALUES (?)", ((f"note {n}",) for n in range(rows))
            )
        return Plan(file.read_bytes(), arms, rows)


def _arm(file: Path, rows: int) -> int:
    """Write some rows, then read the whole table. Every arm does exactly the same."""
    with closing(sqlite3.connect(file)) as connection, connection:
        connection.execute("PRAGMA synchronous=OFF")  # the disk is not what is compared here
        connection.executemany(
            "INSERT INTO event (note) VALUES (?)", ((f"new {n}",) for n in range(rows // 2))
        )
        return sum(1 for _ in connection.execute("SELECT note FROM event"))


def _inherited(plan: Plan) -> Outcome:
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "data.db"
        file.write_bytes(plan.template)
        arms = {str(number): lambda: _arm(file, plan.rows) for number in range(plan.arms)}
        return Outcome(tuple(run_back_to_back(arms).values()))


def _fresh(plan: Plan) -> Outcome:
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "data.db"
        file.write_bytes(plan.template)
        read = []
        with fresh_state(file) as state:
            for _ in range(plan.arms):
                state.restore()
                read.append(_arm(file, plan.rows))
        return Outcome(tuple(read))


def _facts(outcome: Outcome) -> Mapping[str, float]:
    first, last = outcome.rows_read[0], outcome.rows_read[-1]
    return {"rows_read_first_arm": first, "rows_read_last_arm": last}


SUITE = Suite(
    technique="measurement.arm_state_reset",
    variants=(Variant("back to back", _inherited), Variant("fresh state", _fresh)),
    datasets={
        "small": lambda: make_plan(500, 3),
        "medium": lambda: make_plan(10_000, 4),
        "large": lambda: make_plan(40_000, 4),
    },
    equivalent=lambda a, b: a.rows_read[0] == b.rows_read[0],
    observe=_facts,
    time_is_secondary=True,
    notes="all arms are the same, so a difference between first and last arm is made by the order",
)
