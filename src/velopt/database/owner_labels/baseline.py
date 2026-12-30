"""The usual way: connect without a name, and count connections by state."""

from __future__ import annotations

from typing import Any

import psycopg


def connect(conninfo: str, **options: Any) -> psycopg.Connection[Any]:
    return psycopg.connect(conninfo, **options)


def connections_by_state(connection: psycopg.Connection[Any]) -> dict[str, int]:
    """How many there are. Whose they are is not known."""
    rows = connection.execute(
        "SELECT coalesce(state, 'hidden'), count(*) FROM pg_stat_activity"
        " WHERE backend_type = 'client backend' GROUP BY 1"
    ).fetchall()
    return dict(rows)
