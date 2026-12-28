"""Requests for a case page, of which one in four may and wants to see the history."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from itertools import product
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.decide_before_read import baseline, optimized

ROLES = ("owner", "editor", "reader", "guest")


class Desk(NamedTuple):
    connection: sqlite3.Connection
    requests: list[tuple[int, bool]]


class Served(NamedTuple):
    pages: list[list[Any]]
    queries: int


def shows_history(*, role: str, detail: bool) -> bool:
    """Known from the request alone, before any row is read."""
    return detail and role in ("owner", "editor")


def _open(cases: int) -> Desk:
    connection = sqlite3.connect(":memory:")
    connection.execute(
        "CREATE TABLE history (id INTEGER PRIMARY KEY, parent INTEGER, event TEXT, note TEXT)"
    )
    connection.executemany(
        "INSERT INTO history (parent, event, note) VALUES (?, ?, ?)",
        ((n % cases, f"event {n}", "note " * 30) for n in range(cases * 40)),
    )
    connection.execute("CREATE INDEX history_parent ON history (parent)")
    connection.commit()
    kinds = [shows_history(role=r, detail=d) for r, d in product(ROLES, (True, False))]
    return Desk(connection, [(n % cases, kinds[n % len(kinds)]) for n in range(cases * 2)])


def _run(load: Callable[..., list[Any]]) -> Callable[[Desk], Served]:
    def run(desk: Desk) -> Served:
        queries: list[str] = []
        desk.connection.set_trace_callback(queries.append)
        pages = [
            load(
                desk.connection,
                "history",
                ("id", "event", "note"),
                needed=needed,
                order_by="id",
                where="parent = :case",
                parameters={"case": case},
            )
            for case, needed in desk.requests
        ]
        desk.connection.set_trace_callback(None)
        return Served(pages, len(queries))

    return run


def _close(desk: Desk) -> None:
    desk.connection.close()


SUITE = Suite(
    technique="database.decide_before_read",
    variants=(
        Variant("read, decide", _run(baseline.load_if_needed), setup=_open, teardown=_close),
        Variant("decide, read", _run(optimized.load_if_needed), setup=_open, teardown=_close),
    ),
    datasets={"small": lambda: 60, "medium": lambda: 600, "large": lambda: 3_000},
    equivalent=lambda a, b: a.pages == b.pages,
    observe=lambda served: {"queries": served.queries},
    notes="one request in four needs its rows; the gain follows that share",
)
