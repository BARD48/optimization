"""A table with long texts that is asked for often and changes seldom."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.caching.change_stamp import StampedValue, stamp_of
from velopt.caching.change_stamp.baseline import ReloadedValue, whole_row_stamp

COLUMNS = ("id", "version", "title", "body")
READS = 10

Rows = list[tuple[int, int, str, str]]


@dataclass(frozen=True)
class Outcome:
    sizes: list[int]
    texts: list[str]
    loads: int


class Table:
    """An in-memory database with one table of documents."""

    def __init__(self, count: int) -> None:
        self.database = sqlite3.connect(":memory:")
        self.database.execute(f"CREATE TABLE document ({', '.join(COLUMNS)})")
        bodies = [text(150, seed=number) for number in range(20)]
        rows = [(number, 1, f"title {number}", bodies[number % 20]) for number in range(count)]
        self.database.executemany("INSERT INTO document VALUES (?, ?, ?, ?)", rows)

    def small(self) -> str:
        """The stamp of the two columns that change with each change of a row."""
        found = self.database.execute("SELECT * FROM document LIMIT 0")
        columns = [column[0] for column in found.description]
        rows = self.database.execute("SELECT id, version FROM document")
        return stamp_of(rows, columns=columns, covered=("id", "version"), ignored=("title", "body"))

    def whole(self) -> str:
        return whole_row_stamp(self.database.execute("SELECT * FROM document ORDER BY id"))

    def load(self, stamp: Callable[[], str]) -> tuple[str, dict[int, str]]:
        # One connection that nobody else writes to: the stamp and the rows are one snapshot.
        found = stamp()
        rows = self.database.execute("SELECT id, title, body FROM document")
        return found, {number: f"{title}: {body}" for number, title, body in rows}

    def edit(self, version: int, title: str) -> None:
        self.database.execute(
            "UPDATE document SET version = ?, title = ? WHERE id = 3", (version, title)
        )


def _with(make: Callable[[Table], Any]) -> Callable[[Table], Outcome]:
    def run(table: Table) -> Outcome:
        table.edit(1, "title 3")
        value = make(table)
        sizes, texts = [], []
        for number in range(READS):
            if number == READS // 2:
                table.edit(2, "new title")
            documents = value.get()
            sizes.append(sum(map(len, documents.values())))
            texts.append(documents[3])
        return Outcome(sizes, texts, value.loads)

    return run


def _variant(name: str, make: Callable[[Table], Any]) -> Variant:
    return Variant(name, _with(make), setup=Table, teardown=lambda table: table.database.close())


SUITE = Suite(
    technique="caching.change_stamp",
    variants=(
        _variant("load each time", lambda t: ReloadedValue(lambda: t.load(lambda: ""))),
        _variant("stamp of whole rows", lambda t: StampedValue(t.whole, lambda: t.load(t.whole))),
        _variant("stamp of two columns", lambda t: StampedValue(t.small, lambda: t.load(t.small))),
    ),
    datasets={"small": lambda: 100, "medium": lambda: 1_000, "large": lambda: 3_000},
    equivalent=lambda expected, result: (
        (expected.sizes, expected.texts) == (result.sizes, result.texts)
    ),
    observe=lambda r: {"loads": r.loads},
    notes=f"{READS} reads with one change in the middle; the database is in memory, so there is no "
    "network, whose cost would add to every row that is read",
)
