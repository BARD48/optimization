"""Requests with pauses to a server that closes idle connections after five seconds.

The pauses pass on a clock that is moved by hand, and the server closes when its time is up, so
the result is the same on every run.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.servers import LocalServer, Reply, Request
from velopt.io.idle_before_peer.baseline import HopefulConnection
from velopt.io.idle_before_peer.optimized import SteadyConnection

SERVER_WAITS = 5
PAUSES = (0.1, 0.5, 2.0, 4.5, 5.0, 20.0)


@dataclass(frozen=True)
class Outcome:
    answers: list[tuple[int, bytes]]
    errors: int
    connections: int


class Clock:
    """A clock that stands still until somebody moves it."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def _answer(request: Request) -> Reply:
    return Reply(request.path.encode(), headers={"Keep-Alive": f"timeout={SERVER_WAITS}"})


def _pauses(count: int) -> list[float]:
    return random.Random(count).choices(PAUSES, k=count)


def _start(pauses: list[float]) -> tuple[LocalServer, list[float]]:
    return LocalServer(_answer).__enter__(), pauses


def _stop(prepared: tuple[LocalServer, list[float]]) -> None:
    prepared[0].__exit__(None, None, None)


def talk(
    server: LocalServer,
    pauses: list[float],
    client: SteadyConnection | HopefulConnection,
    clock: Clock,
) -> list[tuple[int, bytes]]:
    """Pause, let the server do what it does after that long, ask."""
    answers = []
    for number, pause in enumerate(pauses):
        clock.now += pause
        if pause >= SERVER_WAITS:
            server.drop_idle()
        answers.append(client.request("GET", f"/{number}"))
    return answers


def _with(
    make: Callable[..., SteadyConnection | HopefulConnection],
) -> Callable[[tuple[LocalServer, list[float]]], Outcome]:
    def run(prepared: tuple[LocalServer, list[float]]) -> Outcome:
        server, pauses = prepared
        clock = Clock()
        client = make(server.host, server.port, clock=clock)
        try:
            answers = talk(server, pauses, client, clock)
        finally:
            client.close()
        return Outcome(answers, getattr(client, "errors", 0), client.opened)

    return run


SUITE = Suite(
    technique="io.idle_before_peer",
    variants=(
        Variant("client waits longer", _with(HopefulConnection), setup=_start, teardown=_stop),
        Variant("client waits less", _with(SteadyConnection), setup=_start, teardown=_stop),
    ),
    datasets={
        "small": lambda: _pauses(12),
        "medium": lambda: _pauses(80),
        "large": lambda: _pauses(200),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda result: {"lost_requests": result.errors, "connections": result.connections},
    time_is_secondary=True,
    notes="the first variant may repeat a lost request only because it is a GET",
)
