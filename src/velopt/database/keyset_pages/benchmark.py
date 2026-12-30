"""Ten pages in a row, deep in a list: by number, and by the place where the last page ended."""

from __future__ import annotations

import random
import sqlite3
from collections.abc import Callable
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.keyset_pages import baseline, optimized

SIZE = 50
PAGES = 10
LISTING: dict[str, Any] = {"order_by": "at", "key": "id", "size": SIZE}
COLUMNS = ("id", "at", "note")


class Reader(NamedTuple):
    """Somebody who has turned pages until ten of them are left."""

    connection: sqlite3.Connection
    number: int
    cursor: str


class Read(NamedTuple):
    rows: list[Any]
    steps: int


def open_log(count: int) -> sqlite3.Connection:
    pick = random.Random(count)
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE events (id INTEGER PRIMARY KEY, at INTEGER, note TEXT)")
    connection.executemany(
        "INSERT INTO events (at, note) VALUES (?, ?)",
        ((pick.randrange(count // 3 + 1), f"event {n}") for n in range(count)),
    )
    connection.execute("CREATE INDEX events_at ON events (at, id)")
    connection.commit()
    return connection


def _open(count: int) -> Reader:
    connection = open_log(count)
    number = count // SIZE - PAGES
    # One large page up to the same place, so that the preparation does not take every step.
    before = {**LISTING, "size": number * SIZE}
    cursor = optimized.fetch_page(connection, "events", (), **before).next
    assert cursor is not None
    return Reader(connection, number, cursor)


def by_number(reader: Reader) -> list[Any]:
    rows: list[Any] = []
    for number in range(reader.number, reader.number + PAGES):
        rows += baseline.fetch_page(reader.connection, "events", COLUMNS, **LISTING, number=number)
    return rows


def by_place(reader: Reader) -> list[Any]:
    rows: list[Any] = []
    cursor: str | None = reader.cursor
    while cursor is not None:
        page = optimized.fetch_page(reader.connection, "events", COLUMNS, **LISTING, cursor=cursor)
        rows += page.rows
        cursor = page.next
    return rows


def counted(read: Callable[[Reader], list[Any]]) -> Callable[[Reader], Read]:
    def run(reader: Reader) -> Read:
        ticks = 0

        def tick() -> int:
            nonlocal ticks
            ticks += 1
            return 0

        reader.connection.set_progress_handler(tick, 1000)
        rows = read(reader)
        reader.connection.set_progress_handler(None, 0)
        return Read(rows, ticks * 1000)

    return run


def _close(reader: Reader) -> None:
    reader.connection.close()


SUITE = Suite(
    technique="database.keyset_pages",
    variants=(
        Variant("offset", counted(by_number), setup=_open, teardown=_close),
        Variant("keyset", counted(by_place), setup=_open, teardown=_close),
    ),
    datasets={"small": lambda: 10_000, "medium": lambda: 50_000, "large": lambda: 200_000},
    equivalent=lambda a, b: a.rows == b.rows,
    observe=lambda read: {"vm_steps": read.steps},
    notes="the last ten pages of the list; vm_steps in thousands",
)
