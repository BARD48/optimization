"""The usual way: every tick opens a connection and runs the statement that claims a job."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Mapping
from typing import Any


class PlainClaimer:
    """Same interface as the optimized one, without the question in front."""

    def __init__(
        self,
        connect: Callable[[], sqlite3.Connection],
        *,
        table: str,
        ready: str,
        claim: str,
        parameters: Callable[[], Mapping[str, Any]] = dict,
        pause: float = 0.2,
    ) -> None:
        self._connect, self._parameters = connect, parameters
        self._claim = claim.replace("{ready}", ready).replace("{table}", table)
        self.pause = pause

    def tick(self) -> tuple[Any, ...] | None:
        connection = self._connect()
        try:
            with connection:
                rows = connection.execute(self._claim, self._parameters()).fetchall()
        finally:
            connection.close()
        return tuple(rows[0]) if rows else None

    def close(self) -> None:
        """There is nothing to close between two ticks."""
        self.pause = 0.0
