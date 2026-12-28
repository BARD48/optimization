"""The usual way: make the change for real, look, and undo it."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any, TypeVar

import psycopg

R = TypeVar("R")


def change_live(
    connect: Callable[[], psycopg.Connection[Any]],
    change: Sequence[str],
    inspect: Callable[[psycopg.Connection[Any]], R],
    *,
    undo: Sequence[str],
) -> R:
    """Commit the change, read, and run ``undo``. Every other session sees it meanwhile."""
    with connect() as session:
        session.autocommit = True
        for statement in change:
            session.execute(statement)  # type: ignore[arg-type]
        try:
            return inspect(session)
        finally:
            for statement in undo:
                session.execute(statement)  # type: ignore[arg-type]
