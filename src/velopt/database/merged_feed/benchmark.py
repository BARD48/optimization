"""Pages of a feed over three tables, read one after the other."""

from __future__ import annotations

import random
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.merged_feed.baseline import fetch_page
from velopt.database.merged_feed.example import table_source
from velopt.database.merged_feed.optimized import FeedSource, MergedFeed

TABLES = ("orders", "messages", "notes")
ROWS = 5_000
SIZE = 20


@dataclass
class Data:
    connection: sqlite3.Connection
    pages: int


class Walk(NamedTuple):
    entries: list[tuple[str, Any, Any, Any]]
    rows_read: int


def _open(pages: int) -> Data:
    pick = random.Random(pages)
    connection = sqlite3.connect(":memory:")
    for table in TABLES:
        connection.execute(
            f"CREATE TABLE {table} (id INTEGER PRIMARY KEY, at INTEGER, owner TEXT, note TEXT)"
        )
        connection.executemany(
            f"INSERT INTO {table} (at, owner, note) VALUES (?, 'ada', ?)",
            ((pick.randrange(ROWS), f"{table} {n}") for n in range(ROWS)),
        )
        connection.execute(f"CREATE INDEX {table}_at ON {table} (at, id)")
    connection.commit()
    return Data(connection, pages)


def _counted(data: Data, count: list[int]) -> dict[str, FeedSource]:
    def counted(source: FeedSource) -> FeedSource:
        def fetch(*arguments: Any) -> list[Any]:
            rows = list(source.fetch(*arguments))
            count[0] += len(rows)
            return rows

        return FeedSource(fetch)

    return {table: counted(table_source(data.connection, table)) for table in TABLES}


def by_offset(data: Data) -> Walk:
    count = [0]
    sources = {name: source.fetch for name, source in _counted(data, count).items()}
    entries: list[tuple[str, Any, Any, Any]] = []
    for number in range(data.pages):
        entries += fetch_page(sources, {}, number=number, size=SIZE)  # type: ignore[arg-type]
    return Walk(entries, count[0])


def by_places(data: Data) -> Walk:
    count = [0]
    feed = MergedFeed(_counted(data, count))
    entries: list[tuple[str, Any, Any, Any]] = []
    token = None
    for _ in range(data.pages):
        page = feed.page(size=SIZE, token=token)
        entries += [(e.source, e.time, e.key, e.value) for e in page.entries]
        token = page.next
    return Walk(entries, count[0])


def _close(data: Data) -> None:
    data.connection.close()


def _variant(name: str, run: Callable[[Data], Walk]) -> Variant:
    return Variant(name, run, setup=_open, teardown=_close)


SUITE = Suite(
    technique="database.merged_feed",
    variants=(_variant("offset", by_offset), _variant("a place per source", by_places)),
    datasets={
        "small": lambda: 5,
        "medium": lambda: 50,
        "large": lambda: 200,
        "first_page": lambda: 1,
    },
    equivalent=lambda a, b: a.entries == b.entries,
    observe=lambda walk: {"rows_read": walk.rows_read},
    notes="pages of 20 from three tables; for the first page alone both read the same",
)
