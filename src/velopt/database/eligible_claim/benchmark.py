"""Workers fetch and end jobs while the oldest jobs in the queue wait for a full resource."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.eligible_claim import baseline, optimized

CLAIMS = 20


class Worked(NamedTuple):
    order: list[int | None]
    burned: int
    changes: int


def _open(blocked: int) -> sqlite3.Connection:
    """``blocked`` old jobs of a resource whose only place is taken, then jobs that can run."""
    connection = sqlite3.connect(":memory:")
    optimized.create_resource_queue(connection)
    connection.execute("INSERT INTO shared_resource VALUES ('full', 1), ('left', 2), ('right', 2)")
    jobs = ["full"] * (blocked + 1) + ["left", "right"] * CLAIMS
    connection.executemany(
        "INSERT INTO resource_job (resource_name, payload) VALUES (?, 'do it')",
        ((name,) for name in jobs),
    )
    connection.execute("UPDATE resource_job SET state = 'running' WHERE id = 1")
    connection.commit()
    return connection


def _run(
    claim: Callable[[sqlite3.Connection], optimized.ResourceJob | None],
) -> Callable[[sqlite3.Connection], Worked]:
    def run(connection: sqlite3.Connection) -> Worked:
        before = connection.total_changes
        order = []
        for _ in range(CLAIMS):
            job = claim(connection)
            order.append(job.id if job else None)
            if job:
                optimized.end_resource_job(connection, job)
        changes = connection.total_changes - before
        (burned,) = connection.execute(
            "SELECT sum(attempts) FROM resource_job WHERE state = 'waiting'"
        ).fetchone()
        with connection:
            connection.execute(
                "UPDATE resource_job SET state = 'waiting', attempts = 0 WHERE id > 1"
                " AND (attempts > 0 OR state = 'done')"
            )
        return Worked(order, burned, changes)

    return run


SUITE = Suite(
    technique="database.eligible_claim",
    variants=(
        Variant(
            "claim, look, return", _run(baseline.claim_then_look), _open, sqlite3.Connection.close
        ),
        Variant("claim if free", _run(optimized.claim_if_free), _open, sqlite3.Connection.close),
    ),
    datasets={"small": lambda: 10, "medium": lambda: 100, "large": lambda: 300},
    equivalent=lambda a, b: a.order == b.order,
    observe=lambda worked: {"burned_attempts": worked.burned, "row_writes": worked.changes},
    notes=f"{CLAIMS} jobs are started and ended behind jobs that cannot start",
)
