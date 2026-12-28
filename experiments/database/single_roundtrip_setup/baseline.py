"""Set up a new session with one statement for each setting."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import psycopg


def setup_session(
    connection: psycopg.Connection[Any], security: Mapping[str, str], settings: Mapping[str, str]
) -> None:
    """The settings hold until the session ends; those for ``security`` are made first."""
    for name, value in (*security.items(), *settings.items()):
        connection.execute("SELECT set_config(%s, %s, false)", (name, value))
    if not connection.autocommit:
        connection.commit()
