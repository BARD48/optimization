"""The usual way: fetch the document, parse it, keep two keys."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping, Sequence
from typing import Any


def select_json_keys(
    connection: sqlite3.Connection,
    table: str,
    column: str,
    keys: Sequence[str],
    *,
    key: str = "id",
    where: str = "1 = 1",
    parameters: Mapping[str, Any] | None = None,
) -> list[tuple[Any, dict[str, Any] | None]]:
    """Every document travels whole and becomes Python objects, whatever is needed of it."""
    cursor = connection.execute(
        f'SELECT "{key}", "{column}" FROM "{table}" WHERE {where} ORDER BY "{key}"',
        parameters or {},
    )
    rows: list[tuple[Any, dict[str, Any] | None]] = []
    for row_key, text in cursor:
        kept: dict[str, Any] | None = None
        if text is not None:
            document = json.loads(text)
            present = document if isinstance(document, dict) else {}
            kept = {name: present[name] for name in keys if name in present}
        rows.append((row_key, kept))
    return rows
