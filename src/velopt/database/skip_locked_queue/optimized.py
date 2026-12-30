"""Claim jobs from a PostgreSQL table without workers waiting for each other.

``FOR UPDATE SKIP LOCKED`` lets a worker pass over rows that somebody else is claiming at this
moment. A claim is one statement that finds, locks and marks its jobs, so no transaction stays
open while a job runs. The mark is a lease with an end: if the worker dies, the job is free again
when the lease is over, and nobody has to notice.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import psycopg
from psycopg import sql

_CREATE = """
CREATE TABLE {table} (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    payload text NOT NULL,
    priority integer NOT NULL DEFAULT 0,
    attempts integer NOT NULL DEFAULT 0,
    lease_until timestamptz,
    done_at timestamptz
)"""
_INDEX = "CREATE INDEX ON {table} (priority DESC, id) WHERE done_at IS NULL"

# MATERIALIZED: the rows are picked once. As a plain subquery the choice could be made again for
# each row of the outer table, and more than `limit` jobs would be taken.
_CLAIM = """
WITH picked AS MATERIALIZED (
    SELECT id FROM {table}
    WHERE done_at IS NULL AND (lease_until IS NULL OR lease_until < statement_timestamp())
    ORDER BY priority DESC, id
    LIMIT %s
    FOR UPDATE SKIP LOCKED
)
UPDATE {table} AS job
SET attempts = job.attempts + 1,
    lease_until = statement_timestamp() + %s * interval '1 second'
FROM picked WHERE job.id = picked.id
RETURNING job.id, job.payload, job.attempts, job.priority"""

_FINISH = """
UPDATE {table} SET done_at = statement_timestamp(), lease_until = NULL
WHERE id = %s AND attempts = %s AND done_at IS NULL"""


@dataclass(frozen=True)
class Job:
    """A claimed job. ``attempt`` is 1 the first time and tells this claim from later ones."""

    id: int
    payload: str
    attempt: int
    priority: int


def _text(query: str, table: str) -> sql.Composed:
    return sql.SQL(query).format(table=sql.Identifier(table))  # type: ignore[arg-type]


def create_queue(connection: psycopg.Connection[Any], table: str = "job") -> None:
    """Create the table and the index that keeps claims fast however many jobs are done."""
    with connection.transaction():
        connection.execute(_text(_CREATE, table))
        connection.execute(_text(_INDEX, table))


def claim(
    connection: psycopg.Connection[Any],
    *,
    lease_seconds: float = 60.0,
    limit: int = 1,
    table: str = "job",
) -> list[Job]:
    """Take up to ``limit`` jobs, the highest priority first, then the oldest.

    Never waits for another worker. An empty list means that no job is free at this moment.
    ``lease_seconds`` must be longer than the job takes: afterwards another worker gets it too.
    Use a connection in autocommit mode; in an open transaction the lease counts only after the
    commit, and until then the rows stay locked.
    """
    if limit < 1 or lease_seconds <= 0:
        raise ValueError("limit must be at least 1 and lease_seconds positive")
    rows = connection.execute(_text(_CLAIM, table), (limit, lease_seconds)).fetchall()
    # RETURNING promises no order.
    return sorted((Job(*row) for row in rows), key=lambda job: (-job.priority, job.id))


def finish_job(connection: psycopg.Connection[Any], job: Job, table: str = "job") -> bool:
    """Mark a job as done. ``False`` if its lease ran out and somebody else has claimed it since.

    To make the job's own writes depend on the answer, call it in the same transaction as those
    writes and roll back on ``False``.
    """
    return connection.execute(_text(_FINISH, table), (job.id, job.attempt)).rowcount == 1
