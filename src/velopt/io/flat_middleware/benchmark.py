"""The same four layers around a streaming application, wrapped both ways."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.io.flat_middleware import baseline, optimized
from velopt.io.flat_middleware.optimized import (
    App,
    Headers,
    Message,
    Receive,
    ResponseLayer,
    Scope,
    Send,
)

CONCURRENT = 20


@dataclass(frozen=True)
class Load:
    requests: int
    pieces: int
    size: int


@dataclass(frozen=True)
class Outcome:
    answers: list[list[Message]]
    log: list[tuple[int, int, int]]
    tasks: int


class _Tag(ResponseLayer):
    name = b"x-one"

    def start(self, status: int, headers: Headers) -> Headers:
        return [*headers, (self.name, str(len(headers)).encode())]


class _OtherTag(_Tag):
    name = b"x-two"


class _Upload(ResponseLayer):
    """Hands the size of the request body to the layers further out."""

    size = 0

    def received(self, message: Message) -> None:
        self.size += len(message.get("body", b""))

    def end(self, error: BaseException | None) -> None:
        self.scope["received"] = self.size


class _Log(ResponseLayer):
    size = 0

    def body(self, data: bytes) -> None:
        self.size += len(data)

    def end(self, error: BaseException | None) -> None:
        self.scope["log"].append((self.scope["number"], self.scope["received"], self.size))


def _application(load: Load) -> App:
    piece = b"x" * load.size

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        body = (await receive())["body"]
        await send({"type": "http.response.start", "status": 200, "headers": [(b"n", body)]})
        for _ in range(load.pieces):
            await send({"type": "http.response.body", "body": piece, "more_body": True})
        await send({"type": "http.response.body", "body": b"", "more_body": False})

    return app


async def _serve(load: Load, app: App) -> Outcome:
    created = 0

    def make_task(loop: asyncio.AbstractEventLoop, work: Any, **options: Any) -> asyncio.Task[Any]:
        nonlocal created
        created += 1
        return asyncio.Task(work, loop=loop, **options)

    log: list[tuple[int, int, int]] = []
    answers: list[list[Message]] = [[] for _ in range(load.requests)]
    numbers = iter(range(load.requests))

    async def connection() -> None:
        for number in numbers:

            async def receive(body: bytes = b"%d" % number) -> Message:
                return {"type": "http.request", "body": body, "more_body": False}

            async def send(message: Message, answer: list[Message] = answers[number]) -> None:
                answer.append(message)

            await app({"type": "http", "number": number, "log": log}, receive, send)

    connections = [asyncio.create_task(connection()) for _ in range(CONCURRENT)]
    asyncio.get_running_loop().set_task_factory(make_task)
    await asyncio.gather(*connections)
    return Outcome(answers, sorted(log), created)


def _run(wrap: Callable[..., App]) -> Callable[[Load], Outcome]:
    def run(load: Load) -> Outcome:
        app = wrap(_application(load), _Log, _Tag, _OtherTag, _Upload)
        return asyncio.run(_serve(load, app))

    return run


SUITE = Suite(
    technique="io.flat_middleware",
    variants=(
        Variant("task and queue per layer", _run(baseline.wrap_with_tasks)),
        Variant("receive and send wrapped", _run(optimized.wrap_responses)),
    ),
    datasets={
        "small": lambda: Load(20, 5, 1000),
        "medium": lambda: Load(60, 20, 1000),
        "large": lambda: Load(100, 60, 1000),
    },
    equivalent=lambda expected, result: (
        (expected.answers, expected.log) == (result.answers, result.log)
    ),
    observe=lambda result: {"tasks_created": result.tasks},
    notes="only the layers are measured: application and server do no work of their own",
)
