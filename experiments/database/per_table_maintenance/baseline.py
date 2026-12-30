"""The usual way: one rule for every table of the server."""

from __future__ import annotations


def due_at(rows: int) -> float:
    """The number of dead rows at which the server cleans a table, as it is delivered."""
    return 50 + 0.2 * rows
