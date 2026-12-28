"""The usual way: let the planner choose."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, LiteralString

import psycopg


def run(
    connection: psycopg.Connection[Any], query: LiteralString, params: Sequence[Any] = ()
) -> list[tuple[Any, ...]]:
    """Right for most queries. The limit is not part of the choice between hash and index."""
    return connection.execute(query, params or None).fetchall()
