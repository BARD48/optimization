"""Look whether the client is still there before starting on its request.

Under load a request waits for its turn, and some clients give up meanwhile. The server is not
told: it learns of it only when it reads or writes, after the work is done. A look at the socket
that neither waits nor takes anything away answers the question beforehand.
"""

from __future__ import annotations

import select
import socket
from collections.abc import Callable, Iterable, Iterator
from typing import TypeVar

Request = TypeVar("Request")
Answer = TypeVar("Answer")

#: Peek without waiting. Windows has no such flag; there the question before it is enough.
_PEEK = socket.MSG_PEEK | getattr(socket, "MSG_DONTWAIT", 0)


def _readable(sock: socket.socket) -> bool:
    """Whether a read would return at once: with data, with the end, or with an error."""
    if hasattr(select, "poll"):  # select() fails for descriptors above 1023 on Unix
        poller = select.poll()
        poller.register(sock, select.POLLIN)
        return bool(poller.poll(0))
    return bool(select.select([sock], [], [], 0)[0])


def peer_closed(sock: socket.socket) -> bool:
    """Whether the other side of a connected stream socket has closed or reset the connection.

    Returns at once in every mode of the socket and consumes nothing. ``True`` is certain, except
    for a client that closed only its sending half and still reads. ``False`` means "not known to
    be closed": while unread data waits, the end behind it is not visible, and a cut cable is not
    noticed. Also ``True`` for a socket closed on this side.

    Call it from the thread that owns the socket. For a TLS socket it looks at the raw bytes.
    """
    if sock.fileno() < 0:
        return True
    try:
        # The method of the plain socket: that of a TLS socket refuses to peek.
        return _readable(sock) and not socket.socket.recv(sock, 1, _PEEK)
    except ConnectionError:
        return True
    except OSError:
        return False  # in doubt the request is served


def answer_waiting(
    waiting: Iterable[tuple[socket.socket, Request]], work: Callable[[Request], Answer]
) -> Iterator[tuple[socket.socket, Answer]]:
    """Do the work for each request whose client is still there when its turn comes."""
    for sock, request in waiting:
        if not peer_closed(sock):
            yield sock, work(request)
