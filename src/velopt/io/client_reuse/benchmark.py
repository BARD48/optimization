"""The same requests to a local server over new connections and over kept ones."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.servers import LocalServer, Request
from velopt.io.client_reuse import baseline, optimized


@dataclass(frozen=True)
class Outcome:
    bodies: list[bytes]
    connections: int


def _answer(request: Request) -> bytes:
    return request.path.encode() * 64


def _start(count: int) -> tuple[LocalServer, list[str]]:
    server = LocalServer(_answer)
    server.__enter__()
    return server, [server.url(f"/item/{number}") for number in range(count)]


def _stop(prepared: tuple[LocalServer, list[str]]) -> None:
    prepared[0].__exit__(None, None, None)


def _counted(
    fetch: Callable[[list[str]], list[bytes]],
) -> Callable[[tuple[LocalServer, list[str]]], Outcome]:
    def run(prepared: tuple[LocalServer, list[str]]) -> Outcome:
        server, urls = prepared
        server.reset()
        return Outcome(fetch(urls), server.connections)

    return run


def _each(urls: list[str]) -> list[bytes]:
    return [baseline.request("GET", url).body for url in urls]


def _pooled(urls: list[str]) -> list[bytes]:
    with optimized.ConnectionPool() as pool:
        return [pool.request("GET", url).body for url in urls]


SUITE = Suite(
    technique="io.client_reuse",
    variants=(
        Variant("connection per request", _counted(_each), setup=_start, teardown=_stop),
        Variant("pool", _counted(_pooled), setup=_start, teardown=_stop),
    ),
    datasets={"small": lambda: 10, "medium": lambda: 100, "large": lambda: 300},
    equivalent=lambda expected, result: expected.bodies == result.bodies,
    observe=lambda result: {"connections": result.connections},
    notes="the server is local and has no TLS, the case where a new connection is cheapest; its"
    " work is part of the time",
)
