"""Accept a slow call at once, do the work from a durable queue and send the result back.

A caller that holds a connection open for minutes runs into somebody's time-out and sends the
work again. Here the answer to the request is a call id, given at once; the same request key gets
the same id. The result is stored first and then sent, signed, to the caller's address. A delivery
that fails is retried on its own, and the result can always be fetched.
"""

from __future__ import annotations

import hashlib
import hmac
import http.client
import json
import os
import sqlite3
import threading
import time
import uuid
from collections.abc import Callable, Collection, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from types import TracebackType
from typing import Any, Self
from urllib.parse import urlsplit

Sender = Callable[[str, Mapping[str, str], bytes, float], int]

_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS calls (seq INTEGER PRIMARY KEY, id TEXT NOT NULL UNIQUE,"
    " caller TEXT NOT NULL, key TEXT NOT NULL, digest TEXT NOT NULL, payload TEXT NOT NULL,"
    " reply_to TEXT NOT NULL, state TEXT NOT NULL, token TEXT, lease_until REAL,"
    " runs INTEGER NOT NULL DEFAULT 0, result TEXT, delivery TEXT, deliveries INTEGER NOT NULL"
    " DEFAULT 0, next_try REAL, UNIQUE (caller, key))",
    "CREATE INDEX IF NOT EXISTS calls_state ON calls (state, seq)",
    "CREATE INDEX IF NOT EXISTS calls_due ON calls (next_try) WHERE delivery = 'pending'",
)


class KeyMismatch(ValueError):
    """The request key was used before for another payload or address."""


class BadDelivery(Exception):
    """A delivery is not signed by the holder of the secret, or is too old."""


@dataclass(frozen=True)
class Accepted:
    call_id: str
    repeated: bool


@dataclass(frozen=True)
class CallView:
    """``state``: queued, running, done or failed. ``delivery``: None until the work has ended,
    then pending, delivered or undelivered."""

    call_id: str
    state: str
    result: Any
    delivery: str | None
    deliveries: int


def allow_list(origins: Collection[str] = ()) -> Callable[[str], bool]:
    """A check of delivery addresses: scheme, host and port must be one of ``origins``.

    Without origins everything is refused. An address with a user name in it is refused.
    """
    known = frozenset(_origin(origin) for origin in origins)
    if None in known:
        raise ValueError("origins must look like 'https://host' or 'http://host:port'")

    def allowed(url: str) -> bool:
        return _origin(url) in known

    return allowed


def _origin(url: str) -> tuple[str, str, int] | None:
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username is not None:
        return None
    return parts.scheme, parts.hostname, port or (443 if parts.scheme == "https" else 80)


def http_send(url: str, headers: Mapping[str, str], body: bytes, timeout: float) -> int:
    """POST the body and return the status. Redirects are not followed: that would leave the
    checked address."""
    parts = urlsplit(url)
    kind = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
    connection = kind(parts.hostname or "", parts.port, timeout=timeout)
    try:
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        connection.request("POST", path, body, dict(headers))
        return connection.getresponse().status
    finally:
        connection.close()


def sign_delivery(secret: bytes, call_id: str, timestamp: int, body: bytes) -> str:
    message = f"{call_id}.{timestamp}.".encode() + body
    return "v1=" + hmac.new(secret, message, hashlib.sha256).hexdigest()


def verify_delivery(
    secret: bytes,
    headers: Mapping[str, str],
    body: bytes,
    *,
    max_age: float = 300.0,
    clock: Callable[[], float] = time.time,
) -> str:
    """For the receiver: return the call id of a genuine, recent delivery, else raise.

    The same delivery can arrive more than once; remember the returned id and drop repeats.
    """
    found = {name.lower(): value for name, value in headers.items()}
    try:
        call_id = found["x-call-id"]
        timestamp = int(found["x-timestamp"])
        signature = found["x-signature"].encode()
    except (KeyError, ValueError):
        raise BadDelivery("headers are missing or malformed") from None
    if not hmac.compare_digest(sign_delivery(secret, call_id, timestamp, body).encode(), signature):
        raise BadDelivery("the signature does not match")
    if abs(clock() - timestamp) > max_age:
        raise BadDelivery("the delivery is too old, or a clock is wrong")
    return call_id


class AcceptDesk:
    """Accepted calls in one SQLite file, shared by threads and processes of one machine.

    Call :meth:`work_one` from as many workers as you like; never more than ``running_limit`` calls
    run at once. A worker that dies gives its call back after ``lease`` seconds (``lease`` must be
    longer than the work takes); a call is begun at most ``max_runs`` times. A delivery is tried
    ``max_deliveries`` times, the pause doubling from ``backoff``; call :meth:`deliver_due` on a
    timer. ``send`` must honour its time limit.
    """

    def __init__(
        self,
        path: str | os.PathLike[str],
        *,
        secret: bytes,
        allowed: Callable[[str], bool] | None = None,
        send: Sender = http_send,
        running_limit: int = 4,
        lease: float = 600.0,
        max_runs: int = 3,
        max_deliveries: int = 5,
        backoff: float = 10.0,
        max_backoff: float = 3600.0,
        send_timeout: float = 10.0,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if len(secret) < 16:
            raise ValueError("the secret needs at least 16 bytes")
        if min(running_limit, max_runs, max_deliveries) < 1:
            raise ValueError("running_limit, max_runs and max_deliveries must be at least 1")
        if min(lease, send_timeout) <= 0 or not 0 <= backoff <= max_backoff:
            raise ValueError("lease and send_timeout positive, 0 <= backoff <= max_backoff")
        self._secret = secret
        self._allowed = allowed or allow_list()
        self._send = send
        self._limit, self._lease, self._max_runs = running_limit, lease, max_runs
        self._max_deliveries = max_deliveries
        self._backoff, self._max_backoff = backoff, max_backoff
        self._send_timeout = send_timeout
        self._clock = clock
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, timeout=30, isolation_level=None, check_same_thread=False)
        try:
            self._db.execute("PRAGMA journal_mode = WAL")
            for statement in _SCHEMA:
                self._db.execute(statement)
        except BaseException:
            self._db.close()
            raise

    def accept(self, caller: str, key: str, payload: Any, reply_to: str) -> Accepted:
        """Store the call and return its id at once. ``key`` is the caller's name for the request.

        ``ValueError`` if the address is not allowed, :class:`KeyMismatch` if the key stands for
        something else. When this returns, the call is on the disk.
        """
        if not self._allowed(reply_to):
            raise ValueError("this delivery address is not allowed")
        body = json.dumps(payload, sort_keys=True, allow_nan=False)
        digest = hashlib.sha256(json.dumps([body, reply_to]).encode()).hexdigest()
        with self._transaction() as db:
            row = db.execute(
                "SELECT id, digest FROM calls WHERE caller = ? AND key = ?", (caller, key)
            ).fetchone()
            if row is not None:
                if row[1] != digest:
                    raise KeyMismatch(f"key {key!r} was used for another request")
                return Accepted(row[0], True)
            call_id = uuid.uuid4().hex
            db.execute(
                "INSERT INTO calls (id, caller, key, digest, payload, reply_to, state)"
                " VALUES (?, ?, ?, ?, ?, ?, 'queued')",
                (call_id, caller, key, digest, body, reply_to),
            )
        return Accepted(call_id, False)

    def work_one(self, work: Callable[[Any], Any]) -> str | None:
        """Run the oldest waiting call and try its first delivery. ``None``: nothing to do, or
        ``running_limit`` calls are running.

        The result must be JSON. An exception of ``work`` ends the call as ``failed`` with the
        error text as result, and that is delivered too.
        """
        claimed = self._claim()
        if claimed is None:
            return None
        call_id, token, payload = claimed
        state, result = "failed", json.dumps("the work was interrupted")
        finished = False
        try:
            try:
                result = json.dumps(work(json.loads(payload)), allow_nan=False)
                state = "done"
            except Exception as error:
                result = json.dumps(f"{type(error).__name__}: {error}")
            finished = True
        finally:
            if finished:
                self._store(call_id, token, state, result)
            else:
                self._give_back(call_id, token)
        self._deliver(call_id)
        return call_id

    def deliver_due(self) -> int:
        """Try every delivery whose pause is over. Returns how many were tried."""
        with self._transaction() as db:
            due = db.execute(
                "SELECT id FROM calls WHERE delivery = 'pending' AND next_try <= ?"
                " ORDER BY next_try",
                (self._clock(),),
            ).fetchall()
        return sum(self._deliver(row[0]) for row in due)

    def fetch(self, caller: str, call_id: str) -> CallView:
        """The call as it stands. ``KeyError`` also when it belongs to another caller."""
        with self._transaction() as db:
            row = db.execute(
                "SELECT state, result, delivery, deliveries FROM calls WHERE id = ? AND caller = ?",
                (call_id, caller),
            ).fetchone()
        if row is None:
            raise KeyError(call_id)
        result = None if row[1] is None else json.loads(row[1])
        return CallView(call_id, row[0], result, row[2], row[3])

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.close()

    def _claim(self) -> tuple[str, str, str] | None:
        now, token = self._clock(), uuid.uuid4().hex
        with self._transaction() as db:
            db.execute(
                "UPDATE calls SET state = 'failed', token = NULL, delivery = 'pending',"
                " next_try = ?, result = ? WHERE state = 'running' AND lease_until <= ?"
                " AND runs >= ?",
                (now, json.dumps("the worker stopped answering"), now, self._max_runs),
            )
            db.execute(
                "UPDATE calls SET state = 'queued', token = NULL"
                " WHERE state = 'running' AND lease_until <= ?",
                (now,),
            )
            # One statement: the free place is counted and taken at once.
            row = db.execute(
                "UPDATE calls SET state = 'running', token = ?, lease_until = ?, runs = runs + 1"
                " WHERE seq = (SELECT min(seq) FROM calls WHERE state = 'queued')"
                " AND (SELECT count(*) FROM calls WHERE state = 'running') < ?"
                " RETURNING id, payload",
                (token, now + self._lease, self._limit),
            ).fetchall()
        return (row[0][0], token, row[0][1]) if row else None

    def _store(self, call_id: str, token: str, state: str, result: str) -> None:
        with self._transaction() as db:
            db.execute(
                "UPDATE calls SET state = ?, result = ?, token = NULL, delivery = 'pending',"
                " next_try = ? WHERE id = ? AND token = ?",
                (state, result, self._clock(), call_id, token),
            )

    def _give_back(self, call_id: str, token: str) -> None:
        with self._transaction() as db:
            db.execute(
                "UPDATE calls SET state = 'queued', token = NULL, runs = runs - 1"
                " WHERE id = ? AND token = ?",
                (call_id, token),
            )

    def _deliver(self, call_id: str) -> bool:
        """One attempt, if one is due. The attempt is counted before it is made."""
        now = self._clock()
        with self._transaction() as db:
            row = db.execute(
                "SELECT reply_to, state, result, deliveries FROM calls"
                " WHERE id = ? AND delivery = 'pending' AND next_try <= ?",
                (call_id, now),
            ).fetchone()
            if row is None:
                return False
            reply_to, state, result, tried = row
            if tried >= self._max_deliveries or not self._allowed(reply_to):
                db.execute("UPDATE calls SET delivery = 'undelivered' WHERE id = ?", (call_id,))
                return False
            db.execute(
                "UPDATE calls SET deliveries = ?, next_try = ? WHERE id = ?",
                (tried + 1, now + 2 * self._send_timeout, call_id),
            )
        body = json.dumps(
            {"call_id": call_id, "state": state, "result": json.loads(result)}
        ).encode()
        stamp = int(now)
        headers = {
            "Content-Type": "application/json",
            "X-Call-Id": call_id,
            "X-Timestamp": str(stamp),
            "X-Signature": sign_delivery(self._secret, call_id, stamp, body),
        }
        try:
            accepted = 200 <= self._send(reply_to, headers, body, self._send_timeout) < 300
        except Exception:
            accepted = False
        with self._transaction() as db:
            if accepted:
                db.execute("UPDATE calls SET delivery = 'delivered' WHERE id = ?", (call_id,))
            else:
                pause = min(self._max_backoff, self._backoff * 2.0 ** min(tried, 60))
                db.execute(
                    "UPDATE calls SET delivery = ?, next_try = ?"
                    " WHERE id = ? AND delivery = 'pending'",
                    (
                        "undelivered" if tried + 1 >= self._max_deliveries else "pending",
                        self._clock() + pause,
                        call_id,
                    ),
                )
        return True

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                yield self._db
                self._db.execute("COMMIT")
            except BaseException:
                if self._db.in_transaction:
                    self._db.execute("ROLLBACK")
                raise
