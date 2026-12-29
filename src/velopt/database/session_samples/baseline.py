"""The usual way: add up how long each statement took."""

from __future__ import annotations

import time
from collections.abc import Sequence
from typing import Any, LiteralString

import psycopg


class Totals:
    """Calls and seconds for each statement text, as statement statistics keep them."""

    def __init__(self) -> None:
        self.statements: dict[str, tuple[int, float]] = {}

    def execute(
        self, connection: psycopg.Connection[Any], query: LiteralString, params: Sequence[Any] = ()
    ) -> list[tuple[Any, ...]]:
        """Run ``query``, count its time, and return its rows.

        Only statements are timed: the pause inside a transaction between two of them is in no
        total, and a statement that waited for a lock looks like a slow one.
        """
        started = time.monotonic()
        try:
            cursor = connection.execute(query, params)
            return cursor.fetchall() if cursor.description else []
        finally:
            calls, seconds = self.statements.get(query, (0, 0.0))
            self.statements[query] = (calls + 1, seconds + time.monotonic() - started)
