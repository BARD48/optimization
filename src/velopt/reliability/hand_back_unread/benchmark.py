"""Three local replicas, one of them not ready: what the client gets from each balancer."""

from __future__ import annotations

import hashlib
import threading
from collections.abc import Callable
from dataclasses import dataclass
from http.server import ThreadingHTTPServer
from typing import Any

from velopt.bench import Suite, Variant
from velopt.reliability.hand_back_unread.baseline import RoundRobin
from velopt.reliability.hand_back_unread.optimized import Answer, Balancer, HandBackHandler


class Replica:
    """A server on 127.0.0.1 that answers a POST with the digest of its body."""

    def __init__(self, ready: bool = True) -> None:
        replica = self
        self.ready, self.served = ready, 0
        self.log: list[str] = []

        class Handler(HandBackHandler):
            timeout = 5

            def is_ready(self) -> bool:
                return replica.ready

            def do_POST(self) -> None:
                body = self.rfile.read(int(self.headers["Content-Length"]))
                replica.served += 1
                answer = hashlib.sha256(body).hexdigest().encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(answer)))
                self.end_headers()
                self.wfile.write(answer)

            def log_message(self, format: str, *args: Any) -> None:
                replica.log.append(format % args)  # the default writes to stderr

        class Server(ThreadingHTTPServer):
            daemon_threads = False  # so that closing waits for the requests

            def server_bind(self) -> None:
                # The parent looks up the host's full name here, which can take seconds.
                self.socket.bind(self.server_address)
                self.server_address = self.socket.getsockname()
                self.server_name, self.server_port = self.server_address[:2]

        self._server = Server(("127.0.0.1", 0), Handler)
        self.address: tuple[str, int] = ("127.0.0.1", self._server.server_port)
        self._thread = threading.Thread(target=self._server.serve_forever, args=(0.02,))
        self._thread.start()

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(10)


@dataclass
class Traffic:
    bodies: list[bytes]


@dataclass
class Running:
    traffic: Traffic
    replicas: list[Replica]
    balancer: RoundRobin | Balancer


def _start(make: Callable[[list[tuple[str, int]]], Any]) -> Callable[[Traffic], Running]:
    def setup(traffic: Traffic) -> Running:
        replicas = [Replica(), Replica(ready=False), Replica()]
        return Running(traffic, replicas, make([replica.address for replica in replicas]))

    return setup


def _stop(running: Running) -> None:
    for replica in running.replicas:
        replica.close()


def _send(running: Running) -> list[Answer]:
    return [running.balancer.request("POST", "/", body) for body in running.traffic.bodies]


def _same_where_answered(expected: list[Answer], result: list[Answer]) -> bool:
    """Every request is answered, and as the usual way answered it wherever it did."""
    return len(expected) == len(result) and all(
        b.status == 200 and (a.status != 200 or a.body == b.body)
        for a, b in zip(expected, result, strict=True)
    )


def _traffic(count: int, size: int) -> Traffic:
    return Traffic([bytes([number % 251]) * size for number in range(count)])


SUITE = Suite(
    technique="reliability.hand_back_unread",
    variants=(
        Variant("one replica per request", _send, _start(RoundRobin), _stop),
        Variant("hand back unread", _send, _start(Balancer), _stop),
    ),
    datasets={
        "small": lambda: _traffic(6, 1_000),
        "medium": lambda: _traffic(15, 20_000),
        "large": lambda: _traffic(30, 100_000),
    },
    equivalent=_same_where_answered,
    observe=lambda answers: {
        "errors_to_client": sum(answer.status != 200 for answer in answers),
        "attempts": sum(answer.attempts for answer in answers),
    },
    time_is_secondary=True,
    notes="one of three replicas is not ready during the whole run",
)
