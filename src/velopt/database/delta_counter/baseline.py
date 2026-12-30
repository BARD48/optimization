"""The two usual ways: add up the events each time, or keep one number per key."""

from __future__ import annotations

import sqlite3
from typing import Any


class RecountCounter:
    """Keeps every event and adds them up on each read."""

    def __init__(self, connection: sqlite3.Connection, name: str = "counter") -> None:
        self._connection = connection
        self._events = f'"{name}_events"'
        self._by_key = f'"{name}_events_key"'

    def create(self) -> None:
        self._connection.execute(
            f"CREATE TABLE IF NOT EXISTS {self._events} "
            "(id INTEGER PRIMARY KEY, key NOT NULL, amount INTEGER NOT NULL)"
        )
        self._connection.execute(
            f"CREATE INDEX IF NOT EXISTS {self._by_key} ON {self._events} (key, amount)"
        )

    def add(self, key: Any, amount: int = 1) -> None:
        self._connection.execute(
            f"INSERT INTO {self._events} (key, amount) VALUES (?, ?)", (key, amount)
        )

    def value(self, key: Any) -> int:
        row = self._connection.execute(
            f"SELECT coalesce(sum(amount), 0) FROM {self._events} WHERE key = ?", (key,)
        ).fetchone()
        return int(row[0])


class HotRowCounter:
    """One row per key, updated in place. Reading is cheap; writers of a key share its row."""

    def __init__(self, connection: sqlite3.Connection, name: str = "counter") -> None:
        self._connection = connection
        self._numbers = f'"{name}_numbers"'

    def create(self) -> None:
        self._connection.execute(
            f"CREATE TABLE IF NOT EXISTS {self._numbers} "
            "(key PRIMARY KEY NOT NULL, total INTEGER NOT NULL) WITHOUT ROWID"
        )

    def add(self, key: Any, amount: int = 1) -> None:
        self._connection.execute(
            f"INSERT INTO {self._numbers} (key, total) VALUES (?, ?) "
            "ON CONFLICT (key) DO UPDATE SET total = total + excluded.total",
            (key, amount),
        )

    def value(self, key: Any) -> int:
        row = self._connection.execute(
            f"SELECT total FROM {self._numbers} WHERE key = ?", (key,)
        ).fetchone()
        return int(row[0]) if row else 0
