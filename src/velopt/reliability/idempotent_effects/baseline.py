"""The usual way: every delivery is taken for a new one."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import Any


class EveryTime:
    """Runs the effect in a transaction, whether it has happened before or not."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._db = connection

    def once(self, key: str, content: Any, effect: Callable[[sqlite3.Connection], Any]) -> Any:
        self._db.execute("BEGIN IMMEDIATE")
        try:
            result = effect(self._db)
            self._db.execute("COMMIT")
        except BaseException:
            self._db.execute("ROLLBACK")
            raise
        return result
