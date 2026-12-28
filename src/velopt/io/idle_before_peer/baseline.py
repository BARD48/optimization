"""The usual way: a generous limit of the client's own, and a second try when it was wrong."""

from __future__ import annotations

import http.client
import time
from collections.abc import Callable


class HopefulConnection:
    """Keeps the connection for ``idle_limit`` seconds, whatever the server does.

    ``errors`` counts the requests that met a closed connection. They are sent again, which is
    only right for requests that may be carried out twice.
    """

    def __init__(
        self,
        host: str,
        port: int,
        *,
        idle_limit: float = 60.0,
        timeout: float = 10.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._connection = http.client.HTTPConnection(host, port, timeout=timeout)
        self._idle_limit, self._clock = idle_limit, clock
        self._idle_since = 0.0
        self.opened = self.errors = 0

    def request(self, method: str, path: str, body: bytes | None = None) -> tuple[int, bytes]:
        if self._clock() - self._idle_since >= self._idle_limit:
            self._connection.close()
        try:
            return self._ask(method, path, body)
        except ConnectionError:
            self.errors += 1
            self._connection.close()
            return self._ask(method, path, body)

    def _ask(self, method: str, path: str, body: bytes | None) -> tuple[int, bytes]:
        if self._connection.sock is None:
            self._connection.connect()
            self.opened += 1
        self._connection.request(method, path, body)
        response = self._connection.getresponse()
        data = response.read()
        self._idle_since = self._clock()
        return response.status, data

    def close(self) -> None:
        self._connection.close()
