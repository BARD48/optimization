"""The usual way: work out all allowed keys, ship them, and search among them."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Collection
from dataclasses import dataclass


@dataclass(frozen=True)
class Expanded:
    rows: list[tuple[int, int]]
    keys_moved: int


def allowed_keys(
    connection: sqlite3.Connection, scopes: Collection[str], excluded: Collection[int], cap: int
) -> list[int]:
    """Every key the caller may use, cut at ``cap``. Nobody is told that it was cut."""
    found = connection.execute(
        "SELECT id FROM doc WHERE scope IN (SELECT value FROM json_each(?))"
        " AND id NOT IN (SELECT value FROM json_each(?)) ORDER BY id LIMIT ?",
        (json.dumps(sorted(scopes)), json.dumps(sorted(excluded)), cap),
    ).fetchall()
    return [key for (key,) in found]


def search(
    connection: sqlite3.Connection,
    scopes: Collection[str],
    excluded: Collection[int],
    *,
    limit: int,
    cap: int = 10_000,
) -> Expanded:
    """The first ``limit`` allowed documents by rank, by way of the list of their keys."""
    keys = allowed_keys(connection, scopes, excluded, cap)
    rows = connection.execute(
        "SELECT id, rank FROM doc WHERE id IN (SELECT value FROM json_each(?))"
        " ORDER BY rank, id LIMIT ?",
        (json.dumps(keys), limit),
    ).fetchall()
    return Expanded(rows, len(keys))
