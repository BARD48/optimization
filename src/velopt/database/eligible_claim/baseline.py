"""The usual way: take the longest waiting job, look at its resource, give it back if full."""

from __future__ import annotations

import sqlite3

from velopt.database.eligible_claim.optimized import ResourceJob

_TAKE = """
UPDATE resource_job SET state = 'running', attempts = attempts + 1 WHERE id = (
    SELECT min(id) FROM resource_job WHERE state = 'waiting' AND id > ?
) RETURNING id, resource_name, payload, attempts"""

_IS_TOO_FULL = """
SELECT count(*) > (SELECT capacity FROM shared_resource WHERE name = :name)
FROM resource_job WHERE resource_name = :name AND state = 'running'"""


def claim_then_look(connection: sqlite3.Connection) -> ResourceJob | None:
    """Two commits for every job that cannot start, and its attempts are counted all the same."""
    passed = 0
    while True:
        with connection:
            rows = connection.execute(_TAKE, (passed,)).fetchall()
        if not rows:
            return None
        job = ResourceJob(*rows[0])
        (too_full,) = connection.execute(_IS_TOO_FULL, {"name": job.resource}).fetchone()
        if not too_full:
            return job
        with connection:
            connection.execute("UPDATE resource_job SET state = 'waiting' WHERE id = ?", (job.id,))
        passed = job.id
