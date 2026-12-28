"""The usual way: connect, and trust that every transaction is ended by somebody."""

from __future__ import annotations

from typing import Any

import psycopg


def open_session(dsn: str) -> psycopg.Connection[Any]:
    """The server's default is no limit: a forgotten transaction lasts as long as its session."""
    return psycopg.connect(dsn)
