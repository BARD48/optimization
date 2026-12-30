"""The usual way: keep every index, or look for zeros once."""

from __future__ import annotations

from typing import Any

import psycopg


def never_scanned(connection: psycopg.Connection[Any]) -> list[str]:
    """The well-known query. It also returns new indexes, unique ones, and all after a reset."""
    rows = connection.execute(
        "SELECT format('%I.%I', schemaname, indexrelname) FROM pg_stat_user_indexes"
        " WHERE idx_scan = 0 ORDER BY pg_relation_size(indexrelid) DESC, 1"
    ).fetchall()
    return [name for (name,) in rows]
