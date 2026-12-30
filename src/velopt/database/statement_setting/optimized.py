"""A PostgreSQL setting that holds for a block and is back to its old value afterwards.

``SET`` changes the whole session. On a pooled connection a forgotten or failed ``RESET`` changes
the next user's queries too, and a ``RESET`` that works still loses a value somebody had set
before. ``SET LOCAL`` ends with the transaction, which solves the first half; inside a larger
transaction it lasts to the end of that one, so there the old value must be put back.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import psycopg
from psycopg.pq import TransactionStatus

_SET = "SELECT set_config(%s, %s, true)"
# The old value is read in a step of its own, so it is surely read before it is changed.
_SWAP = """
WITH before AS MATERIALIZED (SELECT current_setting(%s, true) AS value)
SELECT value, set_config(%s, %s, true) FROM before"""


@contextmanager
def with_setting(
    connection: psycopg.Connection[Any], name: str, value: str | float
) -> Iterator[psycopg.Connection[Any]]:
    """Run the block with the setting ``name`` at ``value``; outside, nothing changes.

    The block is a transaction, or a savepoint in one that is open already: it commits at its
    end, and an error undoes its writes and the setting together. Blocks can be nested, also for
    the same setting. Name and value are sent as parameters, so they cannot be read as SQL.

    A name or value the server does not accept raises its error before the block starts.
    """
    inner = connection.info.transaction_status != TransactionStatus.IDLE
    with connection.transaction():
        if not inner:
            connection.execute(_SET, (name, str(value)))
            yield connection  # the end of the transaction is the end of the setting
            return
        row = connection.execute(_SWAP, (name, name, str(value))).fetchone()
        yield connection
        # Reached on success only: going back to a savepoint takes the setting back as well.
        connection.execute(_SET, (name, row[0] if row else None))
