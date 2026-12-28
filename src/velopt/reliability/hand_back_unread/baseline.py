"""The usual way: each request goes to the replica whose turn it is, and what it says is final."""

from __future__ import annotations

import http.client
import itertools
from collections.abc import Mapping, Sequence

from velopt.reliability.hand_back_unread.optimized import Answer


class RoundRobin:
    """One replica for each request. A connection that breaks becomes status 502."""

    def __init__(self, replicas: Sequence[tuple[str, int]], *, timeout: float = 30.0) -> None:
        self._replicas, self._timeout = list(replicas), timeout
        self._turn = itertools.count()

    def request(
        self, method: str, path: str, body: bytes = b"", headers: Mapping[str, str] | None = None
    ) -> Answer:
        replica = self._replicas[next(self._turn) % len(self._replicas)]
        connection = http.client.HTTPConnection(*replica, timeout=self._timeout)
        try:
            connection.request(
                method, path, body or None, {**(headers or {}), "Connection": "close"}
            )
            with connection.getresponse() as response:
                return Answer(
                    response.status, tuple(response.getheaders()), response.read(), replica
                )
        except (OSError, http.client.HTTPException):
            return Answer(502, (), b"", replica)
        finally:
            connection.close()
