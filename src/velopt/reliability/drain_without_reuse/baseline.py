"""The usual way: the server stops at once, and the client tries again whatever fails."""

from __future__ import annotations

import contextlib
import itertools
import socket
import threading
from collections.abc import Sequence
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Self

Address = tuple[str, int]


class StoppingServer(ThreadingHTTPServer):
    """:meth:`stop` closes everything, as the end of the process would."""

    request_queue_size = 128

    def __init__(self, address: Address, handler: type[BaseHTTPRequestHandler]) -> None:
        self._open: set[Any] = set()
        self.broken = 0
        super().__init__(address, handler)

    def start(self) -> Self:
        threading.Thread(target=self.serve_forever, args=(0.05,), daemon=True).start()
        return self

    def stop(self) -> None:
        self.shutdown()
        self.server_close()
        for connection in list(self._open):
            with contextlib.suppress(OSError):
                connection.shutdown(socket.SHUT_RDWR)

    def process_request(self, request: Any, client_address: Any) -> None:
        self._open.add(request)
        super().process_request(request, client_address)

    def shutdown_request(self, request: Any) -> None:
        super().shutdown_request(request)
        self._open.discard(request)

    def handle_error(self, request: Any, client_address: Any) -> None:
        self.broken += 1  # clients that went away are no news here


class RetryingClient:
    """For one thread. Keeps its connection, and after any failure asks the next server."""

    def __init__(self, replicas: Sequence[Address], *, timeout: float = 1.0) -> None:
        self._replicas, self._timeout = itertools.cycle(replicas), timeout
        self._attempts = 3 * len(replicas)
        self._connection: HTTPConnection | None = None

    def request(self, method: str, path: str, body: bytes | None = None) -> bytes:
        failure: Exception | None = None
        for _ in range(self._attempts):
            if self._connection is None:
                self._connection = HTTPConnection(*next(self._replicas), timeout=self._timeout)
            try:
                self._connection.request(method, path, body)
                return self._connection.getresponse().read()
            except (OSError, HTTPException) as error:
                failure = error
                self.close()
        raise ConnectionError("no server answered") from failure

    def close(self) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None
