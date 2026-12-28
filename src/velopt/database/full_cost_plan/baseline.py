"""The usual way: ``EXPLAIN ANALYZE``, which throws the rows away."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, LiteralString

import psycopg


def explain(
    connection: psycopg.Connection[Any], query: LiteralString, params: Sequence[Any] = ()
) -> dict[str, Any]:
    """The answer of the server, with ``Plan`` and ``Execution Time``. Nothing about the output."""
    with connection.transaction(force_rollback=True):
        row = connection.execute(
            f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {query}", params or None
        ).fetchone()
    explained: dict[str, Any] = row[0][0] if row else {}
    return explained
