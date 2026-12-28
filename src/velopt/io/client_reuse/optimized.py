"""Keep HTTP connections open and use them again, a bounded number per server and identity.

A new connection costs a round trip, two with TLS, and a handshake on both sides, for every
request. A pool pays that once. It has to know three things: how many connections it may hold, when
one is too old to trust, and whose connection it is, because a server may tie a login to it.
"""

from __future__ import annotations

import hashlib
import http.client
import ssl
import threading
import time
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import TracebackType
from urllib.parse import urlsplit

IDEMPOTENT = frozenset({"GET", "HEAD", "PUT", "DELETE", "OPTIONS", "TRACE"})
_CREDENTIALS = frozenset({"authorization", "proxy-authorization", "cookie"})
#: The other side had closed the connection. RemoteDisconnected (no answer) is a ConnectionError.
_LOST = (ConnectionError, ssl.SSLEOFError, ssl.SSLZeroReturnError)

Key = tuple[str, str, int, str]


class PoolTimeout(TimeoutError):
    """Every connection allowed for this server stayed busy for longer than the caller waits."""


@dataclass(frozen=True)
class PoolResponse:
    status: int
    headers: http.client.HTTPMessage  # looked up without regard to case
    body: bytes


@dataclass
class _Kept:
    connection: http.client.HTTPConnection
    idle_since: float


class ConnectionPool:
    """HTTP/1.1 requests over kept connections. Safe for threads; close it, or use ``with``.

    At most ``per_server`` connections exist per scheme, host, port and identity. A connection is
    not used again once it has been idle for ``idle_limit`` seconds: keep that below the server's
    own limit. ``timeout`` bounds the connect, each read, and the wait for a free connection.
    """

    def __init__(
        self,
        *,
        per_server: int = 4,
        idle_limit: float = 15.0,
        timeout: float = 10.0,
        tls: ssl.SSLContext | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if per_server < 1 or idle_limit < 0 or timeout <= 0:
            raise ValueError("per_server >= 1, idle_limit >= 0 and timeout > 0 are needed")
        self._per_server, self._idle_limit, self._timeout = per_server, idle_limit, timeout
        self._tls = tls
        self._clock = clock
        self._changed = threading.Condition()
        self._idle: dict[Key, deque[_Kept]] = {}
        self._busy: dict[Key, int] = {}
        self._closed = False

    def request(
        self,
        method: str,
        url: str,
        *,
        body: bytes | None = None,
        headers: Mapping[str, str] | None = None,
        identity: str | None = None,
    ) -> PoolResponse:
        """Send one request and read the whole answer. Every status is an answer; no redirects.

        ``identity`` names whose connection this is. By default it follows from the credentials
        among ``headers``, so requests with different ones never share a connection.

        When a kept connection turns out to be closed before any answer arrived, an idempotent
        request is sent once more, on a new connection. Every other failure is raised.
        """
        method, given = method.upper(), dict(headers or {})
        key, target = _split(url, _identity(given) if identity is None else identity)
        connection, kept = self._take(key)
        reusable = False
        try:
            try:
                response = _send(connection, method, target, body, given)
            except _LOST:
                if not kept or method not in IDEMPOTENT:
                    raise
                connection.close()
                connection = self._connect(key)
                response = _send(connection, method, target, body, given)
            answer = PoolResponse(response.status, response.headers, response.read())
            reusable = connection.sock is not None  # http.client drops it when the server asks to
            return answer
        finally:
            self._give_back(key, connection, reusable)

    def close(self) -> None:
        """Close the idle connections now and the busy ones when they come back."""
        with self._changed:
            self._closed = True
            idle = [kept.connection for line in self._idle.values() for kept in line]
            self._idle.clear()
            self._changed.notify_all()
        for connection in idle:
            connection.close()

    def __enter__(self) -> ConnectionPool:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.close()

    def _connect(self, key: Key) -> http.client.HTTPConnection:
        scheme, host, port, _ = key
        if scheme == "https":
            return http.client.HTTPSConnection(host, port, timeout=self._timeout, context=self._tls)
        return http.client.HTTPConnection(host, port, timeout=self._timeout)

    def _take(self, key: Key) -> tuple[http.client.HTTPConnection, bool]:
        """A connection and whether it was used before. The freshest idle one comes first."""
        end = time.monotonic() + self._timeout
        with self._changed:
            while True:
                if self._closed:
                    raise RuntimeError("the pool is closed")
                self._drop_expired()
                line = self._idle.get(key)
                if line:
                    connection, used = line.pop().connection, True
                    break
                if self._busy.get(key, 0) < self._per_server:
                    connection, used = self._connect(key), False
                    break
                if not self._changed.wait(max(0.0, end - time.monotonic())):
                    raise PoolTimeout(f"{self._per_server} connections to {key[1]} are all busy")
            self._busy[key] = self._busy.get(key, 0) + 1
            return connection, used

    def _drop_expired(self) -> None:
        oldest = self._clock() - self._idle_limit
        for key, line in list(self._idle.items()):
            while line and line[0].idle_since <= oldest:
                line.popleft().connection.close()
            if not line:
                del self._idle[key]

    def _give_back(self, key: Key, connection: http.client.HTTPConnection, reusable: bool) -> None:
        with self._changed:
            self._busy[key] -= 1
            if not self._busy[key]:
                del self._busy[key]
            keep = reusable and not self._closed
            if keep:
                line = self._idle.setdefault(key, deque())
                line.append(_Kept(connection, self._clock()))
            self._changed.notify_all()
        if not keep:
            connection.close()


def _send(
    connection: http.client.HTTPConnection,
    method: str,
    target: str,
    body: bytes | None,
    headers: dict[str, str],
) -> http.client.HTTPResponse:
    connection.request(method, target, body, headers)
    return connection.getresponse()


def _identity(headers: Mapping[str, str]) -> str:
    """A digest of the credentials, so that the secrets themselves are not kept in the key."""
    secrets = sorted((n.lower(), v) for n, v in headers.items() if n.lower() in _CREDENTIALS)
    return hashlib.sha256(repr(secrets).encode()).hexdigest() if secrets else ""


def _split(url: str, identity: str) -> tuple[Key, str]:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError(f"not an http address: {url!r}")
    if parts.username is not None:
        raise ValueError("credentials belong in a header, not in the address")
    port = parts.port or (443 if parts.scheme == "https" else 80)
    target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    return (parts.scheme, parts.hostname, port, identity), target
