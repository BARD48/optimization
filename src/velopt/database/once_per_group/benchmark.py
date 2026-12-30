"""A hash of the folder for each document: costly, and the same for all documents in a folder."""

from __future__ import annotations

import hashlib
import sqlite3
from collections.abc import Callable
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.once_per_group import baseline, optimized

EACH = 40


class Library(NamedTuple):
    connection: sqlite3.Connection
    calls: list[None]


class Labelled(NamedTuple):
    rows: list[Any]
    calls: int


def open_library(folders: int, rounds: int = 25) -> Library:
    connection = sqlite3.connect(":memory:")
    calls: list[None] = []

    def seal(folder: int | None) -> str | None:
        """Some tens of microseconds of work that depends on the folder alone."""
        calls.append(None)
        if folder is None:
            return None
        return hashlib.pbkdf2_hmac("sha256", b"seal", str(folder).encode(), rounds).hex()[:12]

    connection.create_function("seal", 1, seal, deterministic=True)
    connection.execute("CREATE TABLE documents (id INTEGER PRIMARY KEY, folder INTEGER)")
    connection.executemany(
        "INSERT INTO documents (folder) VALUES (?)",
        ((n % folders or None,) for n in range(folders * EACH)),
    )
    connection.commit()
    return Library(connection, calls)


def label(function: Callable[..., list[Any]]) -> Callable[[Library], Labelled]:
    def run(library: Library) -> Labelled:
        library.calls.clear()
        rows = function(library.connection, "documents", key="id", group="folder", function="seal")
        return Labelled(rows, len(library.calls))

    return run


def _close(library: Library) -> None:
    library.connection.close()


SUITE = Suite(
    technique="database.once_per_group",
    variants=(
        Variant(
            "once per row", label(baseline.per_group_function), setup=open_library, teardown=_close
        ),
        Variant(
            "once per parent",
            label(optimized.per_group_function),
            setup=open_library,
            teardown=_close,
        ),
    ),
    datasets={"small": lambda: 12, "medium": lambda: 80, "large": lambda: 300},
    equivalent=lambda a, b: a.rows == b.rows,
    observe=lambda labelled: {"function_calls": labelled.calls},
    notes=f"{EACH} documents in each folder; the gain depends on the cost of the function",
)
