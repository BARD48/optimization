"""Clients download files and upload new ones, through the application or straight to the store."""

from __future__ import annotations

import random
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.servers import LocalServer, Reply, Request, ask
from velopt.io.direct_transfer import baseline, optimized

KEY = random.Random(1).randbytes(32)
#: What the application shows the store when it relays. Clients never see it.
INTERNAL = {"X-Internal": "yes"}


@dataclass(frozen=True)
class Files:
    count: int
    size: int


@dataclass(frozen=True)
class Outcome:
    downloaded: list[bytes]
    stored: dict[str, bytes]
    through_application: int


class _World:
    """A store, an application in front of it, and both ways to get at a file."""

    def __init__(self, files: Files) -> None:
        self.count = files.count
        self.original = {
            f"file {n}.bin": random.Random(n).randbytes(files.size) for n in range(files.count)
        }
        self.stored = dict(self.original)
        self.store = LocalServer(self._store).__enter__()
        self.application = LocalServer(self._application).__enter__()

    def _store(self, request: Request) -> Reply:
        name = request.path[1:].replace("%20", " ")
        if request.headers.get("X-Internal") != "yes":
            try:
                name = optimized.check_link(
                    request.method, request.path, keys={"a": KEY}, size=len(request.body)
                ).name
            except optimized.LinkRefused:
                return Reply(status=403)
        if request.method == "PUT":
            self.stored[name] = request.body
            return Reply()
        return Reply(self.stored[name])

    def _application(self, request: Request) -> Reply:
        kind, name = request.path[1:].replace("%20", " ").split("/")
        if kind == "link":
            method = "GET" if name in self.original else "PUT"
            limit = None if method == "GET" else 100_000_000
            link = optimized.sign_link(
                self.store.url(), name, key_id="a", key=KEY, method=method, max_bytes=limit
            )
            return Reply(link.encode())
        if request.method == "PUT":
            baseline.relay_upload("127.0.0.1", self.store.port, name, INTERNAL, request.body)
            return Reply()
        size, pieces = baseline.relay_download("127.0.0.1", self.store.port, name, INTERNAL)
        return Reply(pieces, headers={"Content-Length": str(size)})

    def close(self) -> None:
        self.application.__exit__(None, None, None)
        self.store.__exit__(None, None, None)


def _relayed(world: _World, number: int) -> bytes:
    body = ask(world.application.url(f"/file/file%20{number}.bin")).body
    if ask(world.application.url(f"/file/copy%20{number}.bin"), "PUT", body=body).status != 200:
        raise RuntimeError("the upload failed")
    return body


def _direct(world: _World, number: int) -> bytes:
    link = ask(world.application.url(f"/link/file%20{number}.bin")).body.decode()
    body = ask(link).body
    link = ask(world.application.url(f"/link/copy%20{number}.bin")).body.decode()
    if ask(link, "PUT", body=body).status != 200:
        raise RuntimeError("the upload failed")
    return body


def _run(client: Callable[[_World, int], bytes]) -> Callable[[_World], Outcome]:
    def run(world: _World) -> Outcome:
        world.stored = dict(world.original)
        world.application.reset()
        with ThreadPoolExecutor(4) as clients:
            downloaded = list(clients.map(lambda n: client(world, n), range(world.count)))
        carried = world.application.sent + world.application.received
        return Outcome(downloaded, world.stored, carried)

    return run


SUITE = Suite(
    technique="io.direct_transfer",
    variants=(
        Variant("through the application", _run(_relayed), setup=_World, teardown=_World.close),
        Variant("signed links", _run(_direct), setup=_World, teardown=_World.close),
    ),
    datasets={
        "small": lambda: Files(2, 50_000),
        "medium": lambda: Files(10, 1_000_000),
        "large": lambda: Files(8, 4_000_000),
    },
    equivalent=lambda expected, result: (
        (expected.downloaded, expected.stored) == (result.downloaded, result.stored)
    ),
    observe=lambda result: {"bytes_through_application": result.through_application},
    time_is_secondary=True,
    notes="client, application and store share one machine, so the time only shows the direction",
)
