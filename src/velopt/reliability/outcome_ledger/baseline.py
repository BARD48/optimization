"""The usual way: a line in the books when a request is finished."""

from __future__ import annotations

import os
import sqlite3
import threading
from contextlib import suppress


class FinishedLog:
    def __init__(self, path: str | os.PathLike[str]) -> None:
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        with suppress(sqlite3.OperationalError):
            self._db.execute("PRAGMA journal_mode = WAL")
        self._db.execute("PRAGMA synchronous = NORMAL")
        self._db.execute("CREATE TABLE IF NOT EXISTS finished (what TEXT, seconds REAL, cost REAL)")

    def finished(self, what: str, seconds: float, cost: float) -> None:
        with self._lock:
            self._db.execute("INSERT INTO finished VALUES (?, ?, ?)", (what, seconds, cost))

    def totals(self) -> tuple[int, float]:
        with self._lock:
            return self._db.execute(
                "SELECT count(*), coalesce(sum(cost), 0) FROM finished"
            ).fetchone()

    def close(self) -> None:
        self._db.close()
