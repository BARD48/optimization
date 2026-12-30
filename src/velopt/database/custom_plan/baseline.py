"""Run a query again and again, and let driver and server choose the plan."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, LiteralString

import psycopg


def run(
    connection: psycopg.Connection[Any], query: LiteralString, params: Sequence[Any] = ()
) -> list[tuple[Any, ...]]:
    """The rows of ``query``.

    The driver prepares a query it has seen a few times. After some more calls the server may stop
    looking at the values and keep one generic plan for all of them.
    """
    return connection.execute(query, params).fetchall()
