"""Passages with the document they come from: a text of some kilobytes, thirty times or once."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.database.parent_once import baseline, optimized

EACH = 30


def open_library(documents: int) -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE documents (id INTEGER PRIMARY KEY, title TEXT, summary TEXT)")
    connection.execute(
        "CREATE TABLE passages (id INTEGER PRIMARY KEY, document INTEGER, place INTEGER)"
    )
    summary = text(800)
    connection.executemany(
        "INSERT INTO documents VALUES (?, ?, ?)",
        ((n, f"document {n}", f"{n} {summary}") for n in range(documents)),
    )
    connection.executemany(
        "INSERT INTO passages (document, place) VALUES (?, ?)",
        ((n * 7 % documents, n) for n in range(documents * EACH)),
    )
    connection.commit()
    return connection


def load(function: Callable[..., Any]) -> Callable[[sqlite3.Connection], Any]:
    return lambda connection: function(
        connection,
        "documents",
        "passages",
        key="id",
        foreign_key="document",
        parent_columns=("title", "summary"),
        child_columns=("id", "place"),
    )


def parent_characters(pairs: list[tuple[Any, Any]]) -> dict[str, float]:
    """Characters of parent text that were received: texts that are one object count once."""
    texts = {id(parent[1]): len(parent[1]) for _, parent in pairs if parent}
    return {"parent_characters": sum(texts.values())}


SUITE = Suite(
    technique="database.parent_once",
    variants=(
        Variant(
            "flat join",
            load(baseline.children_with_parents),
            setup=open_library,
            teardown=sqlite3.Connection.close,
        ),
        Variant(
            "parents once",
            load(optimized.children_with_parents),
            setup=open_library,
            teardown=sqlite3.Connection.close,
        ),
    ),
    datasets={"small": lambda: 40, "medium": lambda: 300, "large": lambda: 1_500},
    observe=parent_characters,
    notes="parent_characters: parent text the driver turned into Python strings",
)
