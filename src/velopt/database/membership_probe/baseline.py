"""The usual way: load everything the reader may see, then filter the ranking with it."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from itertools import islice
from typing import Any


def visible_top(
    connection: sqlite3.Connection,
    ranking: Iterable[Any],
    grants: str,
    *,
    reader_column: str,
    item_column: str,
    reader: Any,
    limit: int,
) -> list[Any]:
    """The set grows with the reader's rights, whatever the ranking holds."""
    allowed = {
        key
        for (key,) in connection.execute(
            f'SELECT "{item_column}" FROM "{grants}" '
            f'WHERE "{reader_column}" = ? AND "{item_column}" IS NOT NULL',
            (reader,),
        )
    }
    return list(islice((key for key in ranking if key in allowed), limit))
