"""The usual way: lock the first waiting row, then mark it as taken."""

from __future__ import annotations

from typing import Any

import psycopg
from psycopg import sql

from velopt.database.skip_locked_queue.optimized import Job


def claim(
    connection: psycopg.Connection[Any],
    *,
    lease_seconds: float = 60.0,
    limit: int = 1,
    table: str = "job",
) -> list[Job]:
    """Every worker wants the same first row, so all but one wait for its lock.

    When they wake up, the row is taken, and the statement returns nothing although there are
    more jobs: the caller has to ask again.
    """
    name = sql.Identifier(table)
    with connection.transaction():
        rows = connection.execute(
            sql.SQL(
                "SELECT id, payload, attempts, priority FROM {}"
                " WHERE done_at IS NULL"
                " AND (lease_until IS NULL OR lease_until < statement_timestamp())"
                " ORDER BY priority DESC, id LIMIT %s FOR UPDATE"
            ).format(name),
            (limit,),
        ).fetchall()
        connection.execute(
            sql.SQL(
                "UPDATE {} SET attempts = attempts + 1,"
                " lease_until = statement_timestamp() + %s * interval '1 second'"
                " WHERE id = ANY(%s)"
            ).format(name),
            (lease_seconds, [row[0] for row in rows]),
        )
    return [Job(key, payload, attempts + 1, priority) for key, payload, attempts, priority in rows]
