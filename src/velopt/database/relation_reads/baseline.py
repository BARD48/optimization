"""The usual way: one ratio for the whole database, since whenever the counters began."""

from __future__ import annotations

from typing import Any

import psycopg


def hit_ratio(connection: psycopg.Connection[Any]) -> float:
    """Close to 1 on almost every server, whether or not an important index fits."""
    row = connection.execute(
        "SELECT blks_hit::float8 / greatest(blks_hit + blks_read, 1) FROM pg_stat_database"
        " WHERE datname = current_database()"
    ).fetchone()
    return float(row[0]) if row else 0.0
