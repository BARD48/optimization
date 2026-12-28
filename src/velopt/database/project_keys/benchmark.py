"""Title and state out of structured documents: whole documents against two keys."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.project_keys import baseline, optimized

KEYS = ("title", "state")


class Library(NamedTuple):
    connection: sqlite3.Connection
    characters: int


class Selected(NamedTuple):
    rows: list[tuple[Any, Any]]
    characters: int


def open_library(count: int) -> sqlite3.Connection:
    """Documents of a few kilobytes: some small fields and a list of parts."""
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE documents (id INTEGER PRIMARY KEY, body TEXT)")
    connection.executemany(
        "INSERT INTO documents VALUES (?, ?)",
        (
            (
                n,
                json.dumps(
                    {
                        "title": f"document {n}",
                        **({} if n % 5 == 0 else {"state": None if n % 7 == 0 else "open"}),
                        "parts": [
                            {"id": part, "score": part / 7, "text": f"part {part} of {n}"}
                            for part in range(60)
                        ],
                    }
                ),
            )
            for n in range(count)
        ),
    )
    connection.commit()
    return connection


def _open(fetched: str) -> Callable[[int], Library]:
    def setup(count: int) -> Library:
        connection = open_library(count)
        asked = connection.execute(f"SELECT sum(length({fetched})) FROM documents")
        return Library(connection, asked.fetchone()[0])

    return setup


def _run(select: Callable[..., Any]) -> Callable[[Library], Selected]:
    return lambda library: Selected(
        select(library.connection, "documents", "body", KEYS), library.characters
    )


def _close(library: Library) -> None:
    library.connection.close()


SUITE = Suite(
    technique="database.project_keys",
    variants=(
        Variant(
            "whole document",
            _run(baseline.select_json_keys),
            setup=_open("body"),
            teardown=_close,
        ),
        Variant(
            "two keys",
            _run(optimized.select_json_keys),
            setup=_open("json_extract(body, '$.title', '$.state')"),
            teardown=_close,
        ),
    ),
    datasets={"small": lambda: 200, "medium": lambda: 1_500, "large": lambda: 6_000},
    equivalent=lambda a, b: a.rows == b.rows,
    observe=lambda selected: {"characters_fetched": selected.characters},
    notes="characters_fetched: text the driver receives for the documents, counted beforehand",
)
