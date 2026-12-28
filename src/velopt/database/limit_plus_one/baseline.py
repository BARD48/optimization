"""The usual way: count all matches, then fetch the first of them."""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from typing import Any

from velopt.database.limit_plus_one.optimized import Capped


def fetch_capped(
    connection: sqlite3.Connection,
    sql: str,
    parameters: Mapping[str, Any] | None = None,
    *,
    cap: int,
) -> Capped:
    """Two queries. The first visits every match, only to be compared with the cap."""
    values = dict(parameters or {})
    total = connection.execute(f"SELECT count(*) FROM ({sql}\n)", values).fetchone()[0]
    rows = connection.execute(f"{sql}\nLIMIT :velopt_cap", {**values, "velopt_cap": cap}).fetchall()
    return Capped(rows, total > cap)
