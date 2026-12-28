"""Uploads of which every second one comes without a valid key."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.io.identity_before_body import head_gate
from velopt.io.identity_before_body.baseline import read_then_check

PIECE = 64 * 1024
LIMIT = 1 << 30


@dataclass(frozen=True)
class Outcome:
    statuses: list[int]
    refused_bytes_read: int


def _identify(headers: Mapping[str, str]) -> int | None:
    return None if headers.get("x-key") == "good" else 401


async def _count(scope: Any, receive: Any, send: Any) -> None:
    while (await receive()).get("more_body"):
        pass
    await send({"type": "http.response.start", "status": 201, "headers": []})
    await send({"type": "http.response.body", "body": b""})


def _run(wrap: Callable[..., Any]) -> Callable[[tuple[int, int]], Outcome]:
    async def requests(uploads: int, pieces: int) -> Outcome:
        app = wrap(_count, identify=_identify, max_body=LIMIT)
        statuses: list[int] = []
        refused_read = 0
        for number in range(uploads):
            key = b"good" if number % 2 else b"bad"
            left, read = pieces, 0

            async def receive() -> dict[str, Any]:
                nonlocal left, read
                left -= 1
                body = bytes(PIECE)  # a new buffer, as from a socket
                read += len(body)
                return {"type": "http.request", "body": body, "more_body": left > 0}

            async def send(message: Any) -> None:
                if message["type"] == "http.response.start":
                    statuses.append(message["status"])

            headers = [(b"x-key", key), (b"content-length", str(pieces * PIECE).encode())]
            await app({"type": "http", "headers": headers}, receive, send)
            if key == b"bad":
                refused_read += read
        return Outcome(statuses, refused_read)

    return lambda data: asyncio.run(requests(*data))


SUITE = Suite(
    technique="io.identity_before_body",
    variants=(
        Variant("read, then check", _run(read_then_check)),
        Variant("check the head", _run(head_gate)),
    ),
    datasets={"small": lambda: (10, 16), "medium": lambda: (20, 64), "large": lambda: (30, 128)},
    equivalent=lambda expected, result: expected.statuses == result.statuses,
    observe=lambda o: {"refused_body_bytes_read": o.refused_bytes_read},
    notes="an in-process caller: no network, so only the reading and copying is measured",
)
