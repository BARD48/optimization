"""Two layers around a small streaming application."""

from __future__ import annotations

import asyncio
from typing import Any

from velopt.io.flat_middleware import ResponseLayer, wrap_responses
from velopt.io.flat_middleware.optimized import Headers, Message, Receive, Scope, Send


class NoSniff(ResponseLayer):
    def start(self, status: int, headers: Headers) -> Headers:
        return [*headers, (b"x-content-type-options", b"nosniff")]


class Access(ResponseLayer):
    """One line per request, once it is over, whichever way it ended."""

    status = 0
    size = 0

    def start(self, status: int, headers: Headers) -> Headers:
        self.status = status
        return headers

    def body(self, data: bytes) -> None:
        self.size += len(data)

    def end(self, error: BaseException | None) -> None:
        print(f"  log: {self.scope['path']} {self.status}, {self.size} bytes, error: {error!r}")


async def application(scope: Scope, receive: Receive, send: Send) -> None:
    await send({"type": "http.response.start", "status": 200, "headers": [(b"x-app", b"1")]})
    for number in range(3):
        await send({"type": "http.response.body", "body": b"part %d;" % number, "more_body": True})
        if scope["path"] == "/broken":
            raise RuntimeError("no more data")
    await send({"type": "http.response.body", "body": b""})


async def show(path: str) -> None:
    async def receive() -> Message:
        return {"type": "http.request", "body": b""}

    async def send(message: Any) -> None:
        print("  sent:", message.get("headers") or message.get("body"))

    print(path)
    app = wrap_responses(application, Access, NoSniff)
    try:
        await app({"type": "http", "path": path}, receive, send)
    except RuntimeError as error:
        print("  the server sees:", repr(error))


def main() -> None:
    asyncio.run(show("/fine"))
    asyncio.run(show("/broken"))


if __name__ == "__main__":
    main()
