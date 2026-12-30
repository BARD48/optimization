"""A table read often and changed once, in a way that the fingerprint does notice."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from experiments.caching.count_fingerprint.baseline import ReloadedValue
from experiments.caching.count_fingerprint.optimized import Fingerprint, FingerprintedValue
from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.caching.change_stamp import StampedValue, stamp_of

COLUMNS = ("id", "updated", "version", "body")
READS = 10


@dataclass(frozen=True)
class Outcome:
    sizes: list[int]
    loads: int


class Table:
    """An in-memory database with one table of documents."""

    def __init__(self, count: int) -> None:
        self.database = sqlite3.connect(":memory:")
        self.database.execute(f"CREATE TABLE document ({', '.join(COLUMNS)})")
        bodies = [text(150, seed=number) for number in range(20)]
        rows = [(number, number, 1, bodies[number % 20]) for number in range(count)]
        self.database.executemany("INSERT INTO document VALUES (?, ?, ?, ?)", rows)
        self.count = count

    def fingerprint(self) -> Fingerprint:
        return Fingerprint(
            *self.database.execute("SELECT count(*), max(updated) FROM document").fetchone()
        )

    def stamp(self) -> str:
        rows = self.database.execute("SELECT id, version FROM document")
        return stamp_of(
            rows, columns=COLUMNS, covered=("id", "version"), ignored=("updated", "body")
        )

    def load(self, mark: Callable[[], Any]) -> tuple[Any, dict[int, str]]:
        return mark(), dict(self.database.execute("SELECT id, body FROM document"))

    def edit(self, version: int, body: str) -> None:
        moment = self.count + version
        self.database.execute(
            "UPDATE document SET updated = ?, version = ?, body = ? WHERE id = 3",
            (moment, version, body),
        )


def _variant(name: str, make: Callable[[Table], Any]) -> Variant:
    def run(table: Table) -> Outcome:
        table.edit(1, "short")
        value, sizes = make(table), []
        for number in range(READS):
            if number == READS // 2:
                table.edit(2, "a longer text")
            sizes.append(sum(map(len, value.get().values())))
        return Outcome(sizes, value.loads)

    return Variant(name, run, setup=Table, teardown=lambda table: table.database.close())


SUITE = Suite(
    technique="caching.count_fingerprint",
    variants=(
        _variant("load each time", lambda t: ReloadedValue(lambda: t.load(lambda: None))),
        _variant(
            "count and latest",
            lambda t: FingerprintedValue(t.fingerprint, lambda: t.load(t.fingerprint)),
        ),
        _variant(
            "change_stamp, for comparison",
            lambda t: StampedValue(t.stamp, lambda: t.load(t.stamp)),
        ),
    ),
    datasets={"small": lambda: 100, "medium": lambda: 1_000, "large": lambda: 3_000},
    equivalent=lambda expected, result: expected.sizes == result.sizes,
    observe=lambda r: {"loads": r.loads},
    notes="the one change here is of a kind that the fingerprint sees; with a delete and an insert "
    "its results would not be equal, so do not use it",
)
