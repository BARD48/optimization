"""Count what a PostgreSQL server sends, with a relay on 127.0.0.1. For the example, the
benchmark and the tests; it is not a proxy for real use."""

from __future__ import annotations

import socket
import threading
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from typing import Any

from psycopg.conninfo import conninfo_to_dict, make_conninfo

_PATIENCE = 60.0


class Relay:
    def __init__(self, dsn: str, target: tuple[str, int]) -> None:
        #: Connect here to be counted.
        self.dsn = dsn
        #: Bytes the server has sent so far.
        self.received = 0
        self._target = target
        self._closing = False
        self._sockets: list[socket.socket] = []
        self._threads: list[threading.Thread] = []

    def _pump(self, source: socket.socket, sink: socket.socket, count: bool) -> None:
        try:
            while part := source.recv(65536):
                if count:
                    self.received += len(part)
                sink.sendall(part)
            sink.shutdown(socket.SHUT_WR)
        except OSError:
            pass  # one side is gone; closing the sockets ends the other direction

    def _accept(self, listener: socket.socket) -> None:
        while True:
            try:
                client, _ = listener.accept()
            except OSError:
                return
            if self._closing:
                client.close()
                return
            server = socket.create_connection(self._target, timeout=_PATIENCE)
            self._sockets += [client, server]
            for arguments in ((client, server, False), (server, client, True)):
                thread = threading.Thread(target=self._pump, args=arguments, daemon=True)
                self._threads.append(thread)
                thread.start()


@contextmanager
def counted(server: str) -> Iterator[Relay]:
    """A relay to the server of ``server``, a connection string with a TCP host, without TLS."""
    parts: dict[str, Any] = dict(conninfo_to_dict(server))
    target = (str(parts.get("host", "127.0.0.1")), int(parts.get("port", 5432)))
    listener = socket.create_server(("127.0.0.1", 0))
    parts.update(
        host="127.0.0.1",
        hostaddr="127.0.0.1",
        port=listener.getsockname()[1],
        sslmode="disable",
        gssencmode="disable",
    )
    relay = Relay(make_conninfo(**parts), target)
    acceptor = threading.Thread(target=relay._accept, args=(listener,), daemon=True)
    acceptor.start()
    try:
        yield relay
    finally:
        # On Linux, closing a socket does not wake a thread that waits in accept(). A call does.
        relay._closing = True
        with suppress(OSError):
            socket.create_connection(listener.getsockname(), timeout=_PATIENCE).close()
        listener.close()
        for one in relay._sockets:
            with suppress(OSError):
                one.shutdown(socket.SHUT_RDWR)
            one.close()
        for thread in (acceptor, *relay._threads):
            thread.join(_PATIENCE)
