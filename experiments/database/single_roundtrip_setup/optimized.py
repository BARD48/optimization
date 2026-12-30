"""All settings of a new session in one statement, those that protect data first.

A pool that opens a connection sets a role, a tenant, a search path and some limits on it. Each
one is a round trip to the server. ``set_config`` is a function, so one ``SELECT`` can call it for
all of them. If one is refused, none of them holds.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import psycopg
from psycopg import sql


def setup_session(
    connection: psycopg.Connection[Any], security: Mapping[str, str], settings: Mapping[str, str]
) -> None:
    """Set everything for the rest of the session, in one round trip on an autocommit connection.

    ``security`` is applied before ``settings``, each in its own order. So the settings are made
    with the rights of a role that is set there. A name must not be in both, because a later
    value would replace an earlier one. When the server refuses one, its error is raised and the
    session is as it was: close it instead of using it without its protection.
    """
    pairs = [*security.items(), *settings.items()]
    if len({name.lower() for name, _ in pairs}) < len(pairs):
        raise ValueError("a setting is given twice")
    if not pairs:
        return
    calls = sql.SQL(", ").join([sql.SQL("set_config(%s, %s, false)")] * len(pairs))
    query = sql.SQL("SELECT {}").format(calls)
    values = [text for pair in pairs for text in pair]
    if connection.autocommit:
        connection.execute(query, values)
    else:
        with connection.transaction():  # otherwise the next rollback would take them back
            connection.execute(query, values)
