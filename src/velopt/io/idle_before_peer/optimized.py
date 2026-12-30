"""Give up an idle connection before the server does, so that no request meets a closed one.

Both sides close a connection that has waited too long. If the client is as patient as the server,
or more so, then sooner or later it sends a request at the moment the server hangs up: the request
is lost, and nobody can say whether it was read. The client must be the less patient one, by more
than a message needs to arrive.
"""

from __future__ import annotations

import http.client
import re
import time
from collections.abc import Callable
from types import TracebackType

_TIMEOUT = re.compile(r"(?:^|,)\s*timeout\s*=\s*\"?(\d+)", re.IGNORECASE)


def announced_timeout(keep_alive: str | None) -> float | None:
    """The seconds a server promises in a header such as ``Keep-Alive: timeout=5, max=100``."""
    found = _TIMEOUT.search(keep_alive or "")
    return float(found.group(1)) if found else None


class IdleLimit:
    """How long a connection to one server may have been idle and still carry a request.

    ``default`` holds until the server says how long it waits. From then on the limit is that time
    less ``margin``, or half of it when the margin would leave less. The margin has to cover a
    round trip, because the server starts to count before its answer arrives here.
    """

    def __init__(self, default: float = 4.0, margin: float = 1.0) -> None:
        if default < 0 or margin < 0:
            raise ValueError("default and margin must not be negative")
        self._margin = margin
        self.seconds = default

    def learn(self, keep_alive: str | None) -> None:
        """Take in the ``Keep-Alive`` header of an answer. Without one nothing changes."""
        announced = announced_timeout(keep_alive)
        if announced is not None:
            self.seconds = announced - min(self._margin, announced / 2)

    def allows(self, idle: float) -> bool:
        return idle < self.seconds


class SteadyConnection:
    """One kept HTTP/1.1 connection to one server, renewed before the server would close it.

    For one thread at a time. Close it, or use ``with``. ``opened`` counts the connections made.
    """

    def __init__(
        self,
        host: str,
        port: int,
        *,
        limit: IdleLimit | None = None,
        timeout: float = 10.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._connection = http.client.HTTPConnection(host, port, timeout=timeout)
        self.limit = limit or IdleLimit()
        self._clock = clock
        self._idle_since = 0.0
        self.opened = 0

    def request(self, method: str, path: str, body: bytes | None = None) -> tuple[int, bytes]:
        """Send one request; return the status and the body. A failure closes the connection."""
        idle = self._clock() - self._idle_since
        if self._connection.sock is not None and not self.limit.allows(idle):
            self._connection.close()
        if self._connection.sock is None:
            self._connection.connect()
            self.opened += 1
        try:
            self._connection.request(method, path, body)
            response = self._connection.getresponse()
            data = response.read()
        except BaseException:
            self._connection.close()
            raise
        self.limit.learn(response.headers.get("Keep-Alive"))
        self._idle_since = self._clock()
        return response.status, data

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> SteadyConnection:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.close()
