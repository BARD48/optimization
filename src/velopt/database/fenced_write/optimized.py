"""A transaction that writes only while the job's advisory lock is still held.

A job locks an item on one session and writes on another connection. The lock can be gone long
before the job notices: the network was cut, the server ended the session, the process was
paused. By then another worker may have the lock, and two of them write. A check in the program,
before the write, leaves a gap; a check inside the writing transaction, behind a lock that all
writers of the item share, does not.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import psycopg
from psycopg.pq import TransactionStatus

#: The two-number form is a key space of its own, so this never meets the job's own lock.
_TURN = "SELECT pg_advisory_xact_lock(%s::integer, %s::integer)"
_STILL_HELD = """
SELECT EXISTS (
    SELECT 1 FROM pg_locks
    WHERE locktype = 'advisory' AND granted AND mode = 'ExclusiveLock' AND objsubid = 1
      AND database = (SELECT oid FROM pg_database WHERE datname = current_database())
      AND classid = %s::bigint::oid AND objid = %s::bigint::oid AND pid = %s
)"""


class LockLost(RuntimeError):
    """The session named does not hold the lock. Nothing was written; the job must stop."""


def _signed(half: int) -> int:
    return half - 2**32 if half >= 2**31 else half


@asynccontextmanager
async def fenced(
    connection: psycopg.AsyncConnection[Any], key: int, session_pid: int
) -> AsyncIterator[psycopg.AsyncConnection[Any]]:
    """Open a transaction for writes that need the lock ``pg_advisory_lock(key)``.

    ``session_pid`` is the server process of the session that took the lock
    (``pg_backend_pid()`` there), in the same database. Before the block starts, the transaction
    waits for its turn among all fenced writers of ``key`` and asks the server whether that
    session still holds the lock. If not, :class:`LockLost` is raised, nothing is written and
    the lock is not taken again: whoever has it now owns the item.

    When the lock is lost after the check, the block still commits, and the next holder's fenced
    transaction waits until it has. Writes never mix, and the old holder's next one is refused.

    ``connection`` must not be in a transaction (``ValueError``), because what that transaction
    did before could not be covered. The block commits at its end and rolls back on an error.
    """
    if not -(2**63) <= key < 2**63:
        raise ValueError("an advisory lock's key is a signed 64 bit number")
    if connection.info.transaction_status != TransactionStatus.IDLE:
        raise ValueError("a fenced write must begin its own transaction")
    high, low = (key >> 32) & 0xFFFFFFFF, key & 0xFFFFFFFF
    async with connection.transaction():
        await connection.execute(_TURN, (_signed(high), _signed(low)))
        cursor = await connection.execute(_STILL_HELD, (high, low, session_pid))
        row = await cursor.fetchone()
        if not (row and row[0]):
            raise LockLost(f"session {session_pid} does not hold lock {key} any more")
        yield connection
