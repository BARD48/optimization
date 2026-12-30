"""One update on a toy copy of the data and on the data themselves, rolled back."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.rolled_back_write import baseline, optimized
from velopt.measurement.rolled_back_write.example import close_open_jobs, jobs


@dataclass(frozen=True)
class Measured:
    data_kept: bool
    rows_changed: int


def _variant(measure: Callable[..., optimized.RolledBackCost[int]]) -> Callable[..., Measured]:
    def run(connection: sqlite3.Connection) -> Measured:
        changes = connection.total_changes
        count = connection.execute("SELECT count(*) FROM history").fetchone()[0]
        cost = measure(connection, close_open_jobs, repeats=1)
        kept = (
            connection.execute("SELECT count(*) FROM history").fetchone()[0] == count
            and not connection.in_transaction
            and connection.total_changes >= changes
        )
        return Measured(kept, cost.rows_changed or 0)

    return run


SUITE = Suite(
    technique="measurement.rolled_back_write",
    variants=(
        Variant("toy copy of 100 rows", _variant(baseline.measure_on_copy)),
        Variant("real data, rolled back", _variant(optimized.measure_rolled_back)),
    ),
    datasets={
        "small": lambda: jobs(5_000),
        "medium": lambda: jobs(50_000),
        "large": lambda: jobs(200_000),
    },
    equivalent=lambda a, b: a.data_kept and b.data_kept,
    observe=lambda measured: {"rows_changed": measured.rows_changed},
    time_is_secondary=True,
    notes="rows_changed: how much writing the timed call really did",
)
