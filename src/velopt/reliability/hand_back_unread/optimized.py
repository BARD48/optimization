"""A small agreement between a balancer and its replicas: "I have not read this, ask another".

The replica (:class:`HandBackHandler`) refuses while it is not ready, before it reads the body, with
status 503 and the header ``X-Request-Unread``. The balancer (:class:`Balancer`) offers the body
with ``Expect: 100-continue`` and sends it only when it is asked for, so a refusal costs one small
exchange. Its last choice is told so with ``X-Last-Choice`` and has to answer by itself.

A request is sent to a second replica only if the first one consumed nothing of it, or if its method
may be repeated by definition (RFC 9110, idempotent methods).
"""

from __future__ import annotations

import http.client
import itertools
import socket
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from http.server import BaseHTTPRequestHandler

UNREAD = "X-Request-Unread"
LAST_CHOICE = "X-Last-Choice"
IDEMPOTENT = frozenset({"GET", "HEAD", "OPTIONS", "PUT", "DELETE", "TRACE"})

#: Belong to one connection, or to this agreement: never passed on from the caller's headers.
_OWN = frozenset(
    {
        "connection",
        "content-length",
        "expect",
        "host",
        "keep-alive",
        "te",
        "transfer-encoding",
        "upgrade",
        UNREAD.lower(),
        LAST_CHOICE.lower(),
    }
)


class NoReplica(ConnectionError):
    """Nobody answered, and nobody consumed a request that must not run twice."""


class OutcomeUnknown(ConnectionError):
    """The replica failed with the request under way. It may have run, so it is not repeated."""


class _TryAnother(Exception):
    """This replica gave no answer, and asking another one is safe."""


@dataclass(frozen=True, slots=True)
class Answer:
    status: int
    headers: tuple[tuple[str, str], ...]
    body: bytes
    replica: tuple[str, int]
    attempts: int = 1

    @property
    def handed_back(self) -> bool:
        """The replica says that it read nothing of the request."""
        return self.status == 503 and any(k.lower() == UNREAD.lower() for k, _ in self.headers)


class HandBackHandler(BaseHTTPRequestHandler):
    """Base class of a replica's handler. Override :meth:`is_ready` and add ``do_GET`` and so on."""

    protocol_version = "HTTP/1.1"
    _decided = False

    def is_ready(self) -> bool:
        """Whether to accept a request now. Asked once for each request, before its body is read."""
        return True

    def parse_request(self) -> bool:
        self._decided = False
        return super().parse_request() and (self._decided or self._accept())

    def handle_expect_100(self) -> bool:
        self._decided = True
        return self._accept() and super().handle_expect_100()

    def _accept(self) -> bool:
        if self.headers.get(LAST_CHOICE) or self.is_ready():
            return True
        self.send_response(503)
        self.send_header(UNREAD, "1")
        self.send_header("Content-Length", "0")
        # What follows on this connection could be the body nobody read, not a new request.
        self.send_header("Connection", "close")
        self.end_headers()
        return False


class Balancer:
    """Sends each request to the replicas in turn until one of them answers.

    At most ``attempts`` replicas are asked, plus once more one that handed the request back, when
    the last choice cannot be reached; all of it within ``timeout`` seconds. Thread-safe: requests
    share nothing but the turn. Every attempt opens and closes a connection of its own.
    """

    def __init__(
        self,
        replicas: Sequence[tuple[str, int]],
        *,
        attempts: int = 3,
        timeout: float = 30.0,
        connect_timeout: float = 2.0,
        continue_wait: float = 1.0,
    ) -> None:
        if not replicas or attempts < 1:
            raise ValueError("at least one replica and one attempt")
        if min(timeout, connect_timeout, continue_wait) <= 0:
            raise ValueError("timeouts must be above 0")
        self._replicas = list(replicas)
        self._attempts, self._timeout = attempts, timeout
        self._connect_timeout, self._continue_wait = connect_timeout, continue_wait
        self._turn = itertools.count()

    def request(
        self, method: str, path: str, body: bytes = b"", headers: Mapping[str, str] | None = None
    ) -> Answer:
        """The first real answer, whatever its status.

        Raises :class:`NoReplica` when nobody could be asked, and :class:`OutcomeUnknown` when a
        replica failed after a request of a method like POST was under way.
        """
        method, deadline = method.upper(), time.monotonic() + self._timeout
        passed_on = {k: v for k, v in (headers or {}).items() if k.lower() not in _OWN}
        first = next(self._turn) % len(self._replicas)
        waiting = (self._replicas[first:] + self._replicas[:first])[: self._attempts]
        handed_back: list[tuple[str, int]] = []
        reason: BaseException | None = None
        attempts = 0
        while waiting and time.monotonic() < deadline:
            chosen = waiting.pop(0)
            attempts += 1
            last = not waiting
            try:
                answer = self._ask(chosen, method, path, body, passed_on, last, deadline)
            except _TryAnother as error:
                reason = error.__cause__
                if last and handed_back:  # nobody new is left: one of the unready must answer
                    waiting, handed_back = [handed_back[0]], []
                continue
            if answer.handed_back and not last:
                handed_back.append(chosen)
                continue
            return replace(answer, attempts=attempts)
        raise NoReplica(f"no answer after {attempts} attempts") from reason

    def _ask(
        self,
        replica: tuple[str, int],
        method: str,
        path: str,
        body: bytes,
        headers: Mapping[str, str],
        last: bool,
        deadline: float,
    ) -> Answer:
        limit = max(0.001, min(self._connect_timeout, deadline - time.monotonic()))
        connection = http.client.HTTPConnection(*replica, timeout=limit)
        under_way = False
        try:
            connection.connect()
            line = connection.sock
            line.settimeout(_left(deadline))
            connection.putrequest(method, path, skip_accept_encoding=True)
            for name, value in headers.items():
                connection.putheader(name, value)
            if last:
                connection.putheader(LAST_CHOICE, "1")
            if body:
                connection.putheader("Expect", "100-continue")
            if body or method in ("POST", "PUT", "PATCH"):
                connection.putheader("Content-Length", str(len(body)))
            connection.putheader("Connection", "close")
            under_way = not body  # a complete request is out with the next call
            connection.endheaders()
            if body and _wants_the_body(line, min(self._continue_wait, _left(deadline))):
                under_way = True
                line.settimeout(_left(deadline))
                connection.send(body)
            line.settimeout(_left(deadline))
            with connection.getresponse() as response:
                return Answer(
                    response.status,
                    tuple(response.getheaders()),
                    _read_all(method, response, line, deadline),
                    replica,
                )
        except (OSError, http.client.HTTPException) as error:
            if under_way and method not in IDEMPOTENT:
                raise OutcomeUnknown(f"{method} may have run: {type(error).__name__}") from error
            raise _TryAnother from error
        finally:
            connection.close()


def _left(deadline: float) -> float:
    left = deadline - time.monotonic()
    if left <= 0:
        raise TimeoutError("the time for this request is over")
    return left


def _wants_the_body(line: socket.socket, wait: float) -> bool:
    """Look at the first bytes of the answer without taking them.

    ``100`` asks for the body, any other status is the final answer. A server that does not know
    ``Expect`` stays silent; RFC 9110 lets a client send the body then.
    """
    deadline = time.monotonic() + wait
    try:
        while True:
            line.settimeout(_left(deadline))
            head = line.recv(12, socket.MSG_PEEK)
            if not head:
                raise ConnectionResetError("closed without an answer")
            if len(head) == 12:  # "HTTP/1.1 100"
                return head.endswith(b" 100")
            time.sleep(0.001)  # half a status line: the rest is on its way
    except TimeoutError:
        return True


def _read_all(
    method: str, response: http.client.HTTPResponse, line: socket.socket, deadline: float
) -> bytes:
    parts: list[bytes] = []
    while not response.isclosed():
        line.settimeout(_left(deadline))
        part = response.read1(1 << 16)
        if not part:
            break
        parts.append(part)
    data = b"".join(parts)
    declared = response.getheader("Content-Length", "")
    has_body = method != "HEAD" and response.status not in (204, 304)
    if has_body and declared.isdecimal() and len(data) < int(declared):
        raise http.client.IncompleteRead(data, int(declared) - len(data))
    return data
