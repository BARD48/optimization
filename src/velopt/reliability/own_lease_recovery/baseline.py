"""The usual way: a random token per loan. After a restart nobody knows whose loan it was."""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from collections.abc import Callable
from typing import Any


class LeaseQueue:
    """Jobs in one SQLite file. A job comes back only when its lease has run out."""

    def __init__(
        self,
        path: str | os.PathLike[str],
        *,
        lease: float = 60.0,
        max_attempts: int = 3,
        clock: Callable[[], float],
    ) -> None:
        self._lease, self._max_attempts, self._clock = lease, max_attempts, clock
        self._db = sqlite3.connect(path, timeout=30, isolation_level=None)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS jobs (id INTEGER PRIMARY KEY, payload TEXT NOT NULL,"
            " token TEXT, lease_until REAL NOT NULL DEFAULT 0, attempts INTEGER NOT NULL DEFAULT 0,"
            " result TEXT)"
        )
        self._db.execute("CREATE INDEX IF NOT EXISTS unfinished ON jobs (id) WHERE result IS NULL")

    def put(self, payload: Any) -> None:
        self._db.execute("INSERT INTO jobs (payload) VALUES (?)", (json.dumps(payload),))

    def take(self) -> tuple[int, Any, str] | None:
        now, token = self._clock(), uuid.uuid4().hex
        row = self._db.execute(
            "UPDATE jobs SET token = ?, lease_until = ?, attempts = attempts + 1 WHERE id ="
            " (SELECT id FROM jobs WHERE result IS NULL AND lease_until <= ? AND attempts < ?"
            " ORDER BY id LIMIT 1) RETURNING id, payload, token",
            (token, now + self._lease, now, self._max_attempts),
        ).fetchone()
        return None if row is None else (row[0], json.loads(row[1]), row[2])

    def finish(self, number: int, token: str, result: Any) -> bool:
        changed = self._db.execute(
            "UPDATE jobs SET result = ? WHERE id = ? AND token = ? AND result IS NULL",
            (json.dumps(result), number, token),
        )
        return changed.rowcount == 1

    def close(self) -> None:
        self._db.close()
