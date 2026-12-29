"""The usual way: the driver's default, which is the text format."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, LiteralString

import psycopg


def fetch_binary(
    connection: psycopg.Connection[Any],
    query: LiteralString,
    params: Sequence[Any] | Mapping[str, Any] | None = None,
) -> list[Any]:
    """The rows of one statement. A ``bytea`` value travels as twice as many hexadecimal digits."""
    cursor = connection.execute(query, params)
    return [] if cursor.description is None else cursor.fetchall()
