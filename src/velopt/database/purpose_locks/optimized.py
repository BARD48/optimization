"""Transaction locks with names, on PostgreSQL's advisory locks.

``SELECT ... FOR UPDATE`` on a shared parent row serialises everything that has to do with that
parent: numbering its lines waits for sending its mail. What has to be alone is usually only one
kind of work for one parent. An advisory lock on "this purpose for this key" says just that, and
the server gives it back by itself when the transaction ends, however it ends.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from hashlib import blake2b
from typing import Any

import psycopg

# The old value is read in a step of its own, so it is surely read before it is changed.
_LIMIT = """
WITH before AS MATERIALIZED (SELECT current_setting('lock_timeout') AS value)
SELECT value, set_config('lock_timeout', %s, true) FROM before"""
_LOCK = "SELECT pg_advisory_xact_lock(number) FROM unnest(%s::bigint[]) AS number"


class LockBusy(TimeoutError):
    """Somebody else held the lock for the whole time this caller was willing to wait."""


def lock_number(purpose: str, key: str | int) -> int:
    """The signed 64 bit number that stands for ``purpose`` and ``key``, always the same one.

    It is the BLAKE2b hash, 8 bytes, big endian, of the JSON text ``["purpose", key]``, so other
    programs can compute it too. ``5`` and ``"5"`` are different keys.
    """
    if not isinstance(key, str | int) or isinstance(key, bool):
        raise TypeError(f"a key is a str or an int, not {type(key).__name__}")
    text = json.dumps([purpose, key]).encode()
    return int.from_bytes(blake2b(text, digest_size=8).digest(), "big", signed=True)


@contextmanager
def named_lock(
    connection: psycopg.Connection[Any],
    purpose: str,
    *keys: str | int,
    wait_seconds: float | None = 10.0,
) -> Iterator[None]:
    """Run the block as a transaction that is alone in ``purpose`` for each of ``keys``.

    Work under another purpose, or for other keys, goes on beside it, and so does everything that
    does not ask for a lock. Several keys are locked in one fixed order, whatever the order of
    the arguments, so two callers with the same keys cannot block each other for ever.

    Each lock is waited for at most ``wait_seconds``, or without limit for ``None``. After that
    :class:`LockBusy` is raised, the block has not run, and nothing stays locked.

    The locks end with the transaction. Inside a transaction that is open already the block is a
    savepoint, and the locks stay until the outer transaction ends; that one stays usable after
    ``LockBusy``. Two names may share a number by accident (one chance in 2**64 for a pair): then
    they wait for each other without need, and nothing worse.
    """
    if not keys:
        raise ValueError("at least one key")
    if wait_seconds is not None and not 0.001 <= wait_seconds <= 2_147_483:
        raise ValueError("wait_seconds must be between a millisecond and 24 days, or None")
    numbers = sorted({lock_number(purpose, key) for key in keys})
    limit = "0" if wait_seconds is None else str(round(wait_seconds * 1000))
    with connection.transaction():
        row = connection.execute(_LIMIT, (limit,)).fetchone()
        try:
            connection.execute(_LOCK, (numbers,))
        except psycopg.errors.LockNotAvailable as error:
            raise LockBusy(f"{purpose}: not free within {wait_seconds} seconds") from error
        # The limit was for the locks above; the block has the one of the session again.
        connection.execute("SELECT set_config('lock_timeout', %s, true)", (row and row[0],))
        yield
