"""The usual way: connect, and trust that every statement ends."""

from __future__ import annotations

from typing import Any

import psycopg


def open_session(conninfo: str) -> psycopg.Connection[Any]:
    """A session with the server's default, which is no limit at all."""
    return psycopg.connect(conninfo, autocommit=True)
