"""The usual way: one number for each day, for everybody."""

from __future__ import annotations

import os
import sqlite3
import threading
from collections.abc import Callable
from datetime import UTC, datetime, tzinfo


class OnePool:
    """First come, first served. ``spend`` returns whether there was enough."""

    def __init__(
        self,
        path: str | os.PathLike[str],
        *,
        total: int,
        zone: tzinfo = UTC,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._total, self._zone, self._clock = total, zone, clock
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self._db.execute("CREATE TABLE IF NOT EXISTS spent (day TEXT PRIMARY KEY, amount INTEGER)")

    def spend(self, kind: str, amount: int = 1, *, final: bool = False) -> bool:
        day = self._clock().astimezone(self._zone).date().isoformat()
        with self._lock:
            self._db.execute("INSERT OR IGNORE INTO spent VALUES (?, 0)", (day,))
            changed = self._db.execute(
                "UPDATE spent SET amount = amount + ? WHERE day = ? AND amount + ? <= ?",
                (amount, day, amount, self._total),
            )
            return changed.rowcount == 1

    def close(self) -> None:
        self._db.close()
