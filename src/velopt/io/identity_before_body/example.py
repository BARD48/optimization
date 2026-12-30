"""An upload without a key is answered before one byte of it is read."""

from __future__ import annotations

import asyncio
from typing import Any

from velopt.io.identity_before_body import head_gate


async def upload(scope: Any, receive: Any, send: Any) -> None:
    size = 0
    while True:
        message = await receive()
        size += len(message["body"])
        if not message["more_body"]:
            break
    await send({"type": "http.response.start", "status": 201, "headers": []})
    await send({"type": "http.response.body", "body": str(size).encode()})


def main() -> None:
    app = head_gate(
        upload,
        identify=lambda headers: None if headers.get("x-key") == "good" else 401,
        max_body=10_000_000,
    )

    async def call(key: str) -> None:
        pieces = [b"x" * 100_000] * 5
        read = 0

        async def receive() -> dict[str, Any]:
            nonlocal read
            piece = pieces.pop()
            read += len(piece)
            return {"type": "http.request", "body": piece, "more_body": bool(pieces)}

        async def send(message: Any) -> None:
            if message["type"] == "http.response.start":
                print(f"key {key!r}: status {message['status']}", end="")

        headers = [(b"x-key", key.encode()), (b"content-length", b"500000")]
        await app({"type": "http", "headers": headers}, receive, send)
        print(f", body bytes read: {read:,}")

    async def both() -> None:
        await call("wrong")
        await call("good")

    asyncio.run(both())


if __name__ == "__main__":
    main()
