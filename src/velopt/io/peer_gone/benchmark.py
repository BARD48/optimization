"""A queue of requests of which half were given up before their turn."""

from __future__ import annotations

import json
import select
import socket
import zlib
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.io.peer_gone.baseline import answer_all
from velopt.io.peer_gone.optimized import answer_waiting

Waiting = list[tuple[socket.socket, int]]
Process = Callable[
    [Iterable[tuple[socket.socket, int]], Callable[[int], bytes]],
    Iterator[tuple[socket.socket, bytes]],
]


@dataclass(frozen=True)
class Queue:
    waiting: Waiting
    clients: list[socket.socket]
    there: set[socket.socket]


@dataclass(frozen=True)
class Outcome:
    #: Only what clients that are still there receive.
    useful: list[bytes]
    worked_on: int


def _start(count: int) -> Queue:
    waiting: Waiting = []
    clients, there = [], set()
    for number in range(count):
        client, server = socket.socketpair()
        waiting.append((server, number))
        if number % 2:
            client.close()
            select.select([server], [], [], 5)  # until the end has arrived
        else:
            clients.append(client)
            there.add(server)
    return Queue(waiting, clients, there)


def _stop(queue: Queue) -> None:
    for sock in [*queue.clients, *(server for server, _ in queue.waiting)]:
        sock.close()


def _work(number: int) -> bytes:
    rows = [{"id": row, "value": row * number} for row in range(1000)]
    return zlib.compress(json.dumps(rows).encode())


def _with(process: Process) -> Callable[[Queue], Outcome]:
    def run(queue: Queue) -> Outcome:
        answers = list(process(queue.waiting, _work))
        return Outcome([a for server, a in answers if server in queue.there], len(answers))

    return run


SUITE = Suite(
    technique="io.peer_gone",
    variants=(
        Variant("work on all", _with(answer_all), setup=_start, teardown=_stop),
        Variant("look first", _with(answer_waiting), setup=_start, teardown=_stop),
    ),
    datasets={"small": lambda: 10, "medium": lambda: 40, "large": lambda: 150},
    equivalent=lambda expected, result: expected.useful == result.useful,
    observe=lambda result: {"worked_on": result.worked_on, "useful": len(result.useful)},
    notes="every second client has left; without any that left, looking is pure cost",
)
