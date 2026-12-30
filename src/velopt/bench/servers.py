"""A small HTTP/1.1 server on 127.0.0.1 that counts, for examples, tests and benchmarks.

It keeps connections open, answers each in a thread of its own, and can misbehave on request: cut
an answer short, promise more bytes than it sends, or close every waiting connection at once. It
is a fixture, not a server for real use.
"""

from __future__ import annotations

import http.client
import select
import socket
import socketserver
import threading
import traceback
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from email.message import Message
from http.server import BaseHTTPRequestHandler
from types import TracebackType
from typing import Any
from urllib.parse import urlsplit

_PATIENCE = 5.0


class Cut(Exception):
    """Raised by a handler, or by a body on its way: close the connection here and say no more."""


@dataclass(frozen=True)
class Request:
    """``client`` is the port the client came from: the same number means the same connection."""

    method: str
    path: str
    headers: Message[str, str]  # looked up without regard to case
    body: bytes = b""
    client: int = 0


@dataclass(frozen=True)
class Reply:
    """A body that is not ``bytes`` is sent in chunks, unless ``headers`` declare its length."""

    body: bytes | Iterable[bytes] = b""
    status: int = 200
    headers: Mapping[str, str] = field(default_factory=dict)


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True
    timeout = _PATIENCE  # for one read or write within a request; waiting for one has no limit
    server: _Server

    def log_message(self, format: str, *args: Any) -> None:
        """Stay silent: what happened is in the counters."""
        return

    def handle_one_request(self) -> None:
        """Wait for a request or for the order to leave, whichever comes first."""
        leave = self.server.owner._leave
        ready, _, _ = select.select([self.connection, leave[0]], [], [])
        if leave[0] in ready:
            self.close_connection = True
        else:
            super().handle_one_request()

    def _body(self) -> bytes:
        if "chunked" not in self.headers.get("Transfer-Encoding", "").lower():
            return self.rfile.read(int(self.headers.get("Content-Length") or 0))
        parts = []
        while size := int(self.rfile.readline().split(b";")[0] or b"0", 16):
            parts.append(self.rfile.read(size))
            self.rfile.readline()
        while self.rfile.readline().strip():
            continue
        return b"".join(parts)

    def _answer(self) -> None:
        owner = self.server.owner
        owner._count(busy=1)
        try:
            body = self._body()
            owner._count(requests=1, received=len(body))
            try:
                port = self.client_address[1]
                reply = owner._handle(Request(self.command, self.path, self.headers, body, port))
            except Cut:
                raise
            except Exception:
                reply = Reply(traceback.format_exc().encode(), 500)
            self._send(reply)
        except (Cut, OSError):
            self.close_connection = True
        finally:
            owner._count(busy=-1)

    do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = _answer

    def _send(self, reply: Reply) -> None:
        headers = dict(reply.headers)
        names = {name.lower(): value for name, value in headers.items()}
        body, status = reply.body, reply.status
        bare = status in (204, 304)
        chunked = not bare and not isinstance(body, bytes) and "content-length" not in names
        if chunked:
            headers["Transfer-Encoding"] = "chunked"
        elif not bare and "content-length" not in names and isinstance(body, bytes):
            headers["Content-Length"] = str(len(body))
        phrase = http.client.responses.get(status, "")
        lines = [f"HTTP/1.1 {status} {phrase}", *(f"{n}: {v}" for n, v in headers.items())]
        head = ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1")
        if names.get("connection", "").lower() == "close":
            self.close_connection = True
        if bare or self.command == "HEAD":
            return self._write(head)
        if isinstance(body, bytes):
            self._write(head + body)
            sent = len(body)
        else:
            self._write(head)
            sent = 0
            for piece in body:
                if piece:
                    self._write(b"%x\r\n%b\r\n" % (len(piece), piece) if chunked else piece)
                    sent += len(piece)
            if chunked:
                return self._write(b"0\r\n\r\n")
        if sent != int(names.get("content-length", sent)):
            self.close_connection = True
        return None

    def _write(self, data: bytes) -> None:
        self.wfile.write(data)
        self.server.owner._count(sent=len(data))


class _Server(socketserver.ThreadingTCPServer):
    daemon_threads = True
    request_queue_size = 128

    def __init__(self, owner: LocalServer) -> None:
        self.owner = owner
        super().__init__(("127.0.0.1", 0), _Handler)

    def process_request(self, request: Any, client_address: Any) -> None:
        self.owner._opened(request)
        super().process_request(request, client_address)

    def shutdown_request(self, request: Any) -> None:
        super().shutdown_request(request)
        self.owner._closed(request)

    def handle_error(self, request: Any, client_address: Any) -> None:
        """A client that went away is not worth a trace on the screen."""
        return


class LocalServer:
    """Serve ``handle`` while the ``with`` block runs.

    ``connections``, ``requests``, ``sent`` and ``received`` count since the start or the last
    :meth:`reset`. ``sent`` is every byte written, headers included; ``received`` counts request
    bodies. ``handle`` runs in several threads at once and may return the body alone.
    """

    def __init__(self, handle: Callable[[Request], Reply | bytes]) -> None:
        self._user = handle
        self._changed = threading.Condition()
        self._open: set[socket.socket] = set()
        self._leave = socket.socketpair()
        self._busy = 0
        self.connections = self.requests = self.sent = self.received = 0
        self._server = _Server(self)
        self.host, self.port = "127.0.0.1", int(self._server.server_address[1])
        self._thread = threading.Thread(
            target=self._server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
        )

    def url(self, path: str = "/") -> str:
        return f"http://{self.host}:{self.port}{path}"

    def _handle(self, request: Request) -> Reply:
        reply = self._user(request)
        return Reply(reply) if isinstance(reply, bytes) else reply

    def _count(self, *, busy: int = 0, requests: int = 0, sent: int = 0, received: int = 0) -> None:
        with self._changed:
            self._busy += busy
            self.requests += requests
            self.sent += sent
            self.received += received
            self._changed.notify_all()

    def _opened(self, connection: socket.socket) -> None:
        with self._changed:
            self.connections += 1
            self._open.add(connection)

    def _closed(self, connection: socket.socket) -> None:
        with self._changed:
            self._open.discard(connection)
            self._changed.notify_all()

    @property
    def open_connections(self) -> int:
        with self._changed:
            return len(self._open)

    def reset(self) -> None:
        """Set the counters to zero. Open connections stay open."""
        with self._changed:
            self.connections = self.requests = self.sent = self.received = 0

    def drop_idle(self) -> int:
        """Finish the answers under way, then close every open connection. Returns how many."""
        with self._changed:
            self._changed.wait_for(lambda: not self._busy, _PATIENCE)
            leave, self._leave = self._leave, socket.socketpair()
            return self._drop(leave)

    def _drop(self, leave: tuple[socket.socket, socket.socket]) -> int:
        """Wake whoever waits for a request. Closing its socket from here would not, on Windows."""
        dropped = set(self._open)
        leave[1].send(b"x")
        self._changed.wait_for(lambda: not dropped & self._open, _PATIENCE)
        for end in leave:
            end.close()
        return len(dropped)

    def __enter__(self) -> LocalServer:
        self._thread.start()
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self._server.shutdown()
        self._thread.join(_PATIENCE)
        self._server.server_close()
        with self._changed:
            self._drop(self._leave)


@dataclass(frozen=True)
class Answer:
    status: int
    headers: http.client.HTTPMessage
    body: bytes


def ask(
    url: str,
    method: str = "GET",
    headers: Mapping[str, str] | None = None,
    body: bytes | None = None,
    timeout: float = _PATIENCE,
) -> Answer:
    """One plain request on a connection of its own. Any status is an answer, not an error."""
    parts = urlsplit(url)
    connection = http.client.HTTPConnection(parts.hostname or "", parts.port, timeout=timeout)
    try:
        target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        connection.request(method, target, body, dict(headers or {}))
        response = connection.getresponse()
        return Answer(response.status, response.headers, response.read())
    finally:
        connection.close()
