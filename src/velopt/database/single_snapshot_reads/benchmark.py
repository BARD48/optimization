"""A page asks four questions about one account while another connection books on it."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.single_snapshot_reads import baseline, optimized

PAGES = 3
QUERIES: dict[str, tuple[str, tuple[int, ...]]] = {
    "balance": ("SELECT balance FROM accounts WHERE id = ?", (1,)),
    "bookings": ("SELECT count(*) FROM bookings WHERE account = ?", (1,)),
    "sum": ("SELECT sum(amount) FROM bookings WHERE account = ?", (1,)),
    "latest": ("SELECT id FROM bookings WHERE account = ? ORDER BY id DESC LIMIT 1", (1,)),
}

Answers = dict[str, list[Any]]


class Bank(NamedTuple):
    folder: TemporaryDirectory[str]
    writer: sqlite3.Connection


class Pages(NamedTuple):
    final: tuple[Any, ...]
    connections: int
    disagreeing: int


def _open(count: int) -> Bank:
    folder = TemporaryDirectory()
    writer = sqlite3.connect(Path(folder.name) / "bank.db", isolation_level=None)
    writer.execute("PRAGMA journal_mode = WAL")
    writer.execute("PRAGMA synchronous = OFF")
    writer.execute("CREATE TABLE accounts (id INTEGER PRIMARY KEY, balance INTEGER)")
    writer.execute("CREATE TABLE bookings (id INTEGER PRIMARY KEY, account INTEGER, amount INT)")
    writer.execute("BEGIN")
    writer.executemany("INSERT INTO bookings (account, amount) VALUES (1, 1)", [()] * count)
    writer.execute("INSERT INTO accounts VALUES (1, ?)", (count,))
    writer.execute("COMMIT")
    return Bank(folder, writer)


def _run(
    read: Callable[[Callable[[], sqlite3.Connection]], Answers],
) -> Callable[[Bank], Pages]:
    def run(bank: Bank) -> Pages:
        opened = 0

        def book(statement: str) -> None:
            """Called when a SELECT starts: the other connection commits a booking just before."""
            if statement.startswith("SELECT"):
                bank.writer.execute("BEGIN")
                bank.writer.execute("INSERT INTO bookings (account, amount) VALUES (1, 1)")
                bank.writer.execute("UPDATE accounts SET balance = balance + 1 WHERE id = 1")
                bank.writer.execute("COMMIT")

        def connect() -> sqlite3.Connection:
            nonlocal opened
            opened += 1
            connection = sqlite3.connect(Path(bank.folder.name) / "bank.db", isolation_level=None)
            connection.set_trace_callback(book)
            return connection

        pages = [read(connect) for _ in range(PAGES)]
        disagreeing = sum(page["balance"] != page["sum"] for page in pages)
        # Undo the bookings of this run, so that the next one starts from the same rows.
        added = PAGES * len(QUERIES)
        bank.writer.execute(
            "DELETE FROM bookings WHERE id > (SELECT max(id) FROM bookings) - ?", (added,)
        )
        bank.writer.execute("UPDATE accounts SET balance = balance - ?", (added,))
        with closing(sqlite3.connect(Path(bank.folder.name) / "bank.db")) as quiet:
            final = tuple(quiet.execute(sql, values).fetchall() for sql, values in QUERIES.values())
        return Pages(final, opened, disagreeing)

    return run


def _together(connect: Callable[[], sqlite3.Connection]) -> Answers:
    with closing(connect()) as connection:
        return optimized.read_together(connection, QUERIES)


def _close(bank: Bank) -> None:
    bank.writer.close()
    bank.folder.cleanup()


SUITE = Suite(
    technique="database.single_snapshot_reads",
    variants=(
        Variant(
            "one connection each",
            _run(lambda connect: baseline.read_apart(connect, QUERIES)),
            setup=_open,
            teardown=_close,
        ),
        Variant("one transaction", _run(_together), setup=_open, teardown=_close),
    ),
    datasets={"small": lambda: 1_000, "medium": lambda: 10_000, "large": lambda: 50_000},
    equivalent=lambda a, b: a.final == b.final,
    observe=lambda pages: {
        "connections": pages.connections,
        "disagreeing_pages": pages.disagreeing,
    },
    time_is_secondary=True,
    notes="another connection commits before each question; its time is part of both",
)
