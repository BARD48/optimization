"""A job queue in which every job needs a place at a resource with a limited number of them.

A worker that claims first and looks at the resource afterwards has to give the job back when
the resource is full, and the same job is claimed again a moment later: a write for the claim, a
write for the return, one more attempt on the job's count, and nothing done. Here the free place
is part of the condition of the claim. The statement that looks is the statement that takes.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

_CREATE = (
    """
    CREATE TABLE shared_resource (
        name TEXT PRIMARY KEY NOT NULL,
        capacity INTEGER NOT NULL CHECK (capacity >= 0)
    ) WITHOUT ROWID
    """,
    """
    CREATE TABLE resource_job (
        id INTEGER PRIMARY KEY,
        resource_name TEXT NOT NULL REFERENCES shared_resource (name),
        payload TEXT NOT NULL,
        state TEXT NOT NULL DEFAULT 'waiting',
        attempts INTEGER NOT NULL DEFAULT 0
    )
    """,
    # Finished jobs are in neither, so they stay as small as the work that is left. One index for
    # both states would not do: SQLite uses a partial index only if the query repeats its condition.
    "CREATE INDEX resource_job_waiting ON resource_job (resource_name, id) WHERE state = 'waiting'",
    "CREATE INDEX resource_job_running ON resource_job (resource_name) WHERE state = 'running'",
)

_CLAIM = """
UPDATE resource_job SET state = 'running', attempts = attempts + 1 WHERE id = (
    SELECT min(oldest) FROM (
        SELECT (
            SELECT min(id) FROM resource_job
            WHERE resource_name = shared_resource.name AND state = 'waiting'
        ) AS oldest
        FROM shared_resource
        WHERE capacity > (
            SELECT count(*) FROM resource_job
            WHERE resource_name = shared_resource.name AND state = 'running'
        )
    )
) RETURNING id, resource_name, payload, attempts"""


@dataclass(frozen=True)
class ResourceJob:
    """A claimed job. ``attempt`` counts how often it was really started."""

    id: int
    resource: str
    payload: str
    attempt: int


@contextmanager
def _committed(connection: sqlite3.Connection) -> Iterator[None]:
    """A transaction of its own, unless the caller has one open and decides itself."""
    nested = connection.in_transaction
    try:
        if not nested:
            connection.execute("BEGIN IMMEDIATE")
        yield
        if not nested:
            connection.commit()
    except BaseException:
        if not nested:
            connection.rollback()
        raise


def create_resource_queue(connection: sqlite3.Connection) -> None:
    """Create the tables ``shared_resource`` and ``resource_job`` and the indexes claims need."""
    with _committed(connection):
        for statement in _CREATE:
            connection.execute(statement)


def claim_if_free(connection: sqlite3.Connection) -> ResourceJob | None:
    """Start the longest waiting job among those whose resource has a free place.

    ``None`` means that no job can start now: none waits, or all resources with waiting jobs are
    full. A place is taken by a job in the state ``running``; it is free again when that job
    ends. Changes of ``capacity`` count from the next claim on, also if it falls below the number
    of running jobs.

    Counting and taking are one statement under SQLite's write lock, so any number of workers
    together never exceed a capacity. Commits unless a transaction is open. Raises
    ``sqlite3.OperationalError`` when the lock is not free within the connection's timeout.
    """
    with _committed(connection):
        rows = connection.execute(_CLAIM).fetchall()
    return ResourceJob(*rows[0]) if rows else None


def end_resource_job(
    connection: sqlite3.Connection, job: ResourceJob, *, again: bool = False
) -> bool:
    """End a job and free its place; ``again=True`` puts it back in the queue, at its old place.

    ``False`` if this start of the job is not running any more. Commits unless a transaction is
    open.
    """
    with _committed(connection):
        changed = connection.execute(
            "UPDATE resource_job SET state = ? WHERE id = ? AND attempts = ? AND state = 'running'",
            ("waiting" if again else "done", job.id, job.attempt),
        ).rowcount
    return changed == 1
