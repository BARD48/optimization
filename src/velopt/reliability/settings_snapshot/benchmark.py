"""Requests that need three settings each, kept in SQLite and changed a few times on the way."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from velopt.bench import Suite, Variant
from velopt.reliability.settings_snapshot.baseline import StoreSettings
from velopt.reliability.settings_snapshot.optimized import LiveSettings

NAMES = ("model", "limit", "timeout", "features")


class Store:
    def __init__(self) -> None:
        self.reads = 0
        self._connection = sqlite3.connect(":memory:", check_same_thread=False)
        self._connection.execute("CREATE TABLE settings (name TEXT PRIMARY KEY, value TEXT)")
        self.write(0)

    def write(self, number: int) -> None:
        values = {"model": f"m{number}", "limit": number, "timeout": 1.5, "features": [number]}
        with self._connection:
            self._connection.executemany(
                "REPLACE INTO settings VALUES (?, ?)",
                [(name, json.dumps(value)) for name, value in values.items()],
            )

    def load(self) -> dict[str, Any]:
        self.reads += 1
        rows = self._connection.execute("SELECT name, value FROM settings")
        return {name: json.loads(value) for name, value in rows}

    def close(self) -> None:
        self._connection.close()


@dataclass
class Prepared:
    requests: int
    store: Store = field(default_factory=Store)


@dataclass(frozen=True)
class Served:
    seen: list[tuple[Any, ...]]
    reads: int


def _run(serve: Callable[[Prepared, list[tuple[Any, ...]]], None]) -> Callable[[Prepared], Served]:
    def run(prepared: Prepared) -> Served:
        seen: list[tuple[Any, ...]] = []
        prepared.store.write(0)
        before = prepared.store.reads
        serve(prepared, seen)
        return Served(seen, prepared.store.reads - before)

    return run


def _from_the_store(prepared: Prepared, seen: list[tuple[Any, ...]]) -> None:
    settings = StoreSettings(prepared.store.load)
    for number in range(prepared.requests):
        if number % 100 == 50:
            prepared.store.write(number)
        seen.append(tuple(settings.get(name) for name in NAMES[:3]))


def _from_a_snapshot(prepared: Prepared, seen: list[tuple[Any, ...]]) -> None:
    settings: LiveSettings[Any] = LiveSettings(prepared.store.load)
    for number in range(prepared.requests):
        if number % 100 == 50:
            prepared.store.write(number)
            settings.refresh()  # what the watcher does after ``notify``
        value = settings.current.value
        seen.append(tuple(value[name] for name in NAMES[:3]))


SUITE = Suite(
    technique="reliability.settings_snapshot",
    variants=(
        Variant("read the store", _run(_from_the_store), Prepared, lambda p: p.store.close()),
        Variant("snapshot", _run(_from_a_snapshot), Prepared, lambda p: p.store.close()),
    ),
    datasets={"small": lambda: 100, "medium": lambda: 800, "large": lambda: 2_500},
    equivalent=lambda a, b: a.seen == b.seen,
    observe=lambda served: {"store_reads": served.reads},
)
