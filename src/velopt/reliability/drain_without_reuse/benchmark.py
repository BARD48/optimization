"""Two servers, some clients that never pause, and one of the servers is stopped half way."""

from __future__ import annotations

import collections
import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler
from typing import Any

from velopt.bench import Suite, Variant
from velopt.reliability.drain_without_reuse import baseline, optimized

CLIENTS = 8


@dataclass(frozen=True)
class Outcome:
    answers: dict[str, bytes]
    runs: collections.Counter[str]
    asked: int


def _handler(base: type[BaseHTTPRequestHandler], started: Callable[[str], None]) -> type[Any]:
    class Handler(base):  # type: ignore[misc, valid-type]
        protocol_version = "HTTP/1.1"
        disable_nagle_algorithm = True

        def do_POST(self) -> None:
            order = self.rfile.read(int(self.headers["Content-Length"]))
            started(order.decode())
            time.sleep(0.002)  # the order has an effect; its answer takes a moment
            self.send_response(200)
            self.send_header("Content-Length", str(len(order)))
            self.end_headers()
            self.wfile.write(order[::-1])

        def log_message(self, format: str, *args: object) -> None:
            logging.getLogger(__name__).debug(format, *args)

    return Handler


def _run(
    count: int,
    server: type[Any],
    base: type[BaseHTTPRequestHandler],
    client_for: Callable[[list[Any]], Any],
    stop: Callable[[Any], object],
) -> Outcome:
    runs: collections.Counter[str] = collections.Counter()
    half_done, lock = threading.Event(), threading.Lock()

    def started(order: str) -> None:
        with lock:
            runs[order] += 1
            if len(runs) == count // 2:
                half_done.set()

    servers = [server(("127.0.0.1", 0), _handler(base, started)).start() for _ in range(2)]
    answers: dict[str, bytes] = {}

    def customer(number: int) -> None:
        turned = number % 2  # half of the clients begin with each server
        client = client_for([each.server_address for each in servers[turned:] + servers[:turned]])
        for order in range(number, count, CLIENTS):
            try:
                reply = client.request("POST", "/", str(order).encode())
            except OSError:
                continue
            answers[str(order)] = reply if isinstance(reply, bytes) else reply.body
        client.close()

    customers = [threading.Thread(target=customer, args=(n,)) for n in range(CLIENTS)]
    for thread in customers:
        thread.start()
    half_done.wait(30)
    stop(servers[0])
    for thread in customers:
        thread.join()
    stop(servers[1])
    return Outcome(answers, runs, count)


def _stop_at_once(count: int) -> Outcome:
    return _run(
        count,
        baseline.StoppingServer,
        BaseHTTPRequestHandler,
        baseline.RetryingClient,
        lambda server: server.stop(),
    )


def _drain(count: int) -> Outcome:
    return _run(
        count,
        optimized.DrainingServer,
        optimized.DrainingHandler,
        lambda replicas: optimized.ReplicaClient(replicas, max_idle=0.05, connect_timeout=0.5),
        lambda server: server.drain(announce=0.05, linger=0.2, limit=10),
    )


SUITE = Suite(
    technique="reliability.drain_without_reuse",
    variants=(Variant("stop and retry", _stop_at_once), Variant("drain", _drain)),
    datasets={"small": lambda: 200, "medium": lambda: 800, "large": lambda: 2000},
    equivalent=lambda expected, result: all(
        expected.answers[order] == result.answers[order]
        for order in expected.answers.keys() & result.answers.keys()
    ),
    observe=lambda outcome: {
        "orders": outcome.asked,
        "ran_twice": sum(count > 1 for count in outcome.runs.values()),
        "unanswered": outcome.asked - len(outcome.answers),
    },
    time_is_secondary=True,
    notes="the drain waits on purpose, also when the second server is stopped at the end",
)
