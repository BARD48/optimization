"""A server that says goodbye before it stops, and a client that listens to it.

Clients keep connections open and send the next request on them. If the server closes such a
connection at the same moment, the client cannot know whether its request was run. So a server that
is about to stop first says ``Connection: close`` in every answer, then refuses new connections, and
closes idle ones only when no client would use them any more. What fails then is a connect, and a
connect that fails has sent nothing: it is safe to go to another server.
"""

from __future__ import annotations

import itertools
import math
import selectors
import socket
import threading
import time
from collections.abc import Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass
from http.client import HTTPConnection, HTTPException, HTTPMessage
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BufferedReader
from typing import Any, ClassVar, Self, cast

Address = tuple[str, int]

_LOOK_UP_EVERY = 0.25  # seconds, for the thread of an idle connection


@dataclass(frozen=True)
class DrainReport:
    """``closed_idle`` connections had no request; ``cut`` ones were still working on one."""

    closed_idle: int
    cut: int


class DrainingHandler(BaseHTTPRequestHandler):
    """Derive your handler from this one and write ``do_GET`` and the others as usual."""

    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True
    #: Seconds for a client that stops in the middle of a request. Idle connections have no limit.
    timeout: ClassVar[float | None] = 30.0
    server: DrainingServer

    def send_response(self, code: int, message: str | None = None) -> None:
        super().send_response(code, message)
        if self.server.draining and not self.close_connection:
            self.send_header("Connection", "close")  # also ends the connection after this answer

    def parse_request(self) -> bool:
        if self.server._begin(self.connection):
            return super().parse_request()
        self.close_connection = True
        return False

    def handle_one_request(self) -> None:
        if self._request_comes():
            super().handle_one_request()
            self.server._idle(self.connection)
        else:
            self.close_connection = True

    def handle(self) -> None:
        with selectors.DefaultSelector() as self._selector:
            self._selector.register(self.connection, selectors.EVENT_READ)
            try:
                super().handle()
            except OSError as error:
                expected = isinstance(error, ConnectionError)
                if not (expected or self.server._is_shut(self.connection)):
                    raise

    def _request_comes(self) -> bool:
        """Wait for the next request. False if the connection was given up before one came.

        A plain read would not do: on Windows a thread that is blocked in one does not notice that
        another thread has shut the connection down. So this one looks up from time to time.
        """
        self.connection.settimeout(0)
        try:
            reader = cast("BufferedReader", self.rfile)
            comes = bool(reader.peek(1))  # it may have come together with the last one
        except OSError:
            comes = False  # nothing yet; a broken connection shows when it is read
        finally:
            self.connection.settimeout(self.timeout)
        while not comes and not self.server._is_shut(self.connection):
            comes = bool(self._selector.select(_LOOK_UP_EVERY))
        return comes


class DrainingServer(ThreadingHTTPServer):
    """An HTTP server with one thread for each connection. Stop it with :meth:`drain`."""

    request_queue_size = 128
    server_address: Address

    def __init__(self, address: Address, handler: type[DrainingHandler]) -> None:
        #: True from the start of :meth:`drain`. A health check may tell it to a load balancer.
        self.draining = False
        self._changed = threading.Condition()
        self._draining_once = threading.Lock()
        self._report: DrainReport | None = None
        self._serving = self._nobody_waits = False
        # When each open connection became idle; infinity while it works or is being closed.
        self._since: dict[Any, float] = {}
        self._shut: set[Any] = set()
        super().__init__(address, handler)

    def start(self) -> Self:
        """Serve in a thread of its own."""
        self._serving = True
        threading.Thread(target=self.serve_forever, args=(0.05,), daemon=True).start()
        return self

    def drain(
        self, *, announce: float = 1.0, linger: float = 5.0, limit: float = 30.0
    ) -> DrainReport:
        """Stop without losing a request. Blocks until no connection can bring one any more.

        For ``announce`` seconds new connections are still taken, and every answer carries
        ``Connection: close``. Then the listener closes. A connection is closed when it was idle for
        ``linger`` seconds, which has to be longer than clients keep unused connections. After
        ``limit`` seconds in all, connections that still work are cut. Do not call it from a
        handler. Further calls return the same report.
        """
        if not 0 <= announce <= linger <= limit:
            raise ValueError("needs 0 <= announce <= linger <= limit")
        with self._draining_once:
            if self._report is None:
                end = time.monotonic() + limit
                self.draining = True
                time.sleep(announce)
                if self._serving:
                    self.shutdown()
                # Whoever is connected but not accepted yet would be reset by the close.
                self.timeout = 0
                while not self._nobody_waits and time.monotonic() < end:
                    self.handle_request()
                self.server_close()
                self._report = self._close_connections(linger, end)
            return self._report

    def handle_timeout(self) -> None:
        self._nobody_waits = True

    def process_request(self, request: Any, client_address: Any) -> None:
        with self._changed:
            self._since[request] = time.monotonic()
        super().process_request(request, client_address)

    def shutdown_request(self, request: Any) -> None:
        super().shutdown_request(request)
        with self._changed:
            self._since.pop(request, None)
            self._shut.discard(request)
            self._changed.notify_all()

    def _begin(self, connection: Any) -> bool:
        """A request came in. False if the connection was given up just before that."""
        with self._changed:
            self._since[connection] = math.inf
            return connection not in self._shut

    def _idle(self, connection: Any) -> None:
        with self._changed:
            if connection not in self._shut:
                self._since[connection] = time.monotonic()
                self._changed.notify_all()

    def _is_shut(self, connection: Any) -> bool:
        with self._changed:
            return connection in self._shut

    def _close_connections(self, linger: float, end: float) -> DrainReport:
        closed = 0
        with self._changed:
            while True:
                now = time.monotonic()
                for connection, since in list(self._since.items()):
                    if since + linger <= now:
                        self._shut_down(connection)
                        closed += 1
                left = self._since.keys() - self._shut
                if not left or now >= end:
                    break
                due = min(self._since[connection] for connection in left) + linger
                self._changed.wait(min(due, end) - now)
            working = sum(self._since[connection] == math.inf for connection in left)
            for connection in left:
                self._shut_down(connection)
        return DrainReport(closed + len(left) - working, working)

    def _shut_down(self, connection: socket.socket) -> None:
        """Tell the client that it is over. Its thread notices at its next look."""
        self._shut.add(connection)
        self._since[connection] = math.inf
        with suppress(OSError):
            connection.shutdown(socket.SHUT_RDWR)


class AllRefused(ConnectionError):
    """No server took the connection. Nothing was sent, so the request can be made again."""


class SentButUnanswered(ConnectionError):
    """The request was sent and no answer came. It may have been run: repeat it only if that is
    harmless."""


@dataclass(frozen=True)
class Reply:
    """The whole answer, and which server gave it."""

    status: int
    headers: HTTPMessage  # looked up without regard to case
    body: bytes
    replica: Address


class ReplicaClient:
    """Sends requests to any of several equal servers and keeps connections for the next ones.

    Its rules: a connection that was idle for ``max_idle`` seconds, or that the server has closed,
    is not used again. A server that said ``Connection: close`` or did not take a connection is
    asked last for ``avoid_for`` seconds. When a connect fails, the next server is asked. Once a
    request was sent, it is never sent again. Thread-safe.
    """

    def __init__(
        self,
        replicas: Sequence[Address],
        *,
        max_idle: float = 2.0,
        avoid_for: float = 5.0,
        connect_timeout: float = 1.0,
        timeout: float = 30.0,
    ) -> None:
        if not replicas:
            raise ValueError("needs at least one server")
        self._max_idle, self._avoid_for = max_idle, avoid_for
        self._connect_timeout, self._timeout = connect_timeout, timeout
        self._lock = threading.Lock()
        self._turn = itertools.count()
        self._kept: dict[Address, list[tuple[float, HTTPConnection]]] = {r: [] for r in replicas}
        self._avoided_until = dict.fromkeys(self._kept, -math.inf)

    def request(
        self,
        method: str,
        path: str,
        body: bytes | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> Reply:
        """Raises :class:`AllRefused` or :class:`SentButUnanswered`; both are ``OSError``."""
        failures = []
        for replica in self._order():
            try:
                connection = self._take(replica) or self._connect(replica)
            except OSError as error:
                self._avoid(replica)
                failures.append(f"{replica[0]}:{replica[1]}: {error}")
                continue
            try:
                connection.request(method, path, body, dict(headers or {}))
                response = connection.getresponse()
                content = response.read()
            except (OSError, HTTPException) as error:
                connection.close()
                self._avoid(replica)
                raise SentButUnanswered(f"{method} {path} at {replica}: {error!r}") from error
            if response.will_close:
                connection.close()
                self._avoid(replica)
            else:
                with self._lock:
                    self._kept[replica].append((time.monotonic(), connection))
            return Reply(response.status, response.headers, content, replica)
        raise AllRefused("; ".join(failures))

    def close(self) -> None:
        """Close the kept connections. Those in use are closed or kept when their answer is in."""
        with self._lock:
            kept = [connection for each in self._kept.values() for _, connection in each]
            for each in self._kept.values():
                each.clear()
        for connection in kept:
            connection.close()

    def _order(self) -> list[Address]:
        """In turn, with those to be avoided at the end."""
        with self._lock:
            replicas, now = list(self._kept), time.monotonic()
            first = next(self._turn) % len(replicas)
            turned = replicas[first:] + replicas[:first]
            return sorted(turned, key=lambda replica: self._avoided_until[replica] > now)

    def _avoid(self, replica: Address) -> None:
        with self._lock:
            self._avoided_until[replica] = time.monotonic() + self._avoid_for

    def _take(self, replica: Address) -> HTTPConnection | None:
        while True:
            with self._lock:
                if not self._kept[replica]:
                    return None
                since, connection = self._kept[replica].pop()
            if time.monotonic() - since < self._max_idle and _is_open(connection.sock):
                return connection
            connection.close()

    def _connect(self, replica: Address) -> HTTPConnection:
        connection = HTTPConnection(*replica, timeout=self._connect_timeout)
        connection.connect()
        connection.sock.settimeout(self._timeout)
        return connection


def _is_open(idle: socket.socket) -> bool:
    """An idle connection has nothing to read, unless the other side has closed it."""
    before = idle.gettimeout()
    try:
        idle.settimeout(0)
        idle.recv(1, socket.MSG_PEEK)
    except BlockingIOError:
        return True
    except OSError:
        return False
    finally:
        idle.settimeout(before)
    return False
