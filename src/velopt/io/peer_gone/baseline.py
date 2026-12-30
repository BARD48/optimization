"""The usual way: every request in the queue is worked on, and only sending fails."""

from __future__ import annotations

import socket
from collections.abc import Callable, Iterable, Iterator

from velopt.io.peer_gone.optimized import Answer, Request


def answer_all(
    waiting: Iterable[tuple[socket.socket, Request]], work: Callable[[Request], Answer]
) -> Iterator[tuple[socket.socket, Answer]]:
    """Do the work for each request."""
    for sock, request in waiting:
        yield sock, work(request)
