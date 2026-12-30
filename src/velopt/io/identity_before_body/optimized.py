"""Refuse a caller from the request's head, before its body is read into memory.

A handler that reads the whole body and then looks at the key pays for every upload that it was
always going to refuse. Who the caller is and how much it says it sends are in the headers. The
body is read only after both are accepted, and counted while it is read.

The interface is ASGI, ``await app(scope, receive, send)``. No framework is needed.
"""

from __future__ import annotations

import asyncio
import inspect
from collections.abc import Awaitable, Callable, Mapping, MutableMapping
from typing import Any

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
App = Callable[[Scope, Receive, Send], Awaitable[None]]
Identify = Callable[[Mapping[str, str]], "int | Awaitable[int | None] | None"]


class BodyRejected(Exception):
    """Raised inside the application's ``receive`` when the body breaks the rules. ``status`` is
    what the caller is answered with, unless the application has begun its answer."""

    def __init__(self, status: int, reason: str) -> None:
        super().__init__(reason)
        self.status = status


def head_gate(
    app: App,
    *,
    identify: Identify,
    max_body: int,
    drain: int = 65536,
    drain_timeout: float = 5.0,
) -> App:
    """``app`` behind a check of the request's head.

    ``identify(headers)`` (names in lower case) returns ``None`` to let the caller in, or the
    status to refuse with. It may be a coroutine function. A declared size above ``max_body`` is
    refused with 413, contradicting or malformed length headers with 400, and none of these reads
    the body. The declared size is not trusted: while the application reads, bytes are counted,
    and more than declared or allowed raises :class:`BodyRejected` there.

    After a refusal a rest of at most ``drain`` bytes is read and dropped, within
    ``drain_timeout`` seconds, so that the connection can be used again; otherwise the answer
    says ``Connection: close``. A caller that waits for ``100 Continue`` is never asked to send.
    """
    if max_body < 0 or drain < 0 or drain_timeout <= 0:
        raise ValueError("max_body and drain must not be negative, drain_timeout positive")

    async def gated(scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await app(scope, receive, send)
        headers, problem, declared = _read_head(scope)
        status = 400 if problem else None
        if status is None:
            answer = identify(headers)
            status = await answer if inspect.isawaitable(answer) else answer
        if status is None and declared is not None and declared > max_body:
            status = 413
        if status is not None:
            waiting = "100-continue" in headers.get("expect", "").lower()
            # Contradicting lengths leave no way to tell where the body ends.
            reusable = not problem and not waiting and (declared is None or declared <= drain)
            if reusable:
                reusable = await _drain(receive, drain, drain_timeout)
            return await _answer(send, status, close=not reusable)

        read = 0
        started = False

        async def counted() -> Message:
            nonlocal read
            message = await receive()
            if message["type"] == "http.request":
                read += len(message.get("body", b""))
                if read > max_body:
                    raise BodyRejected(413, f"more than {max_body} bytes")
                if declared is not None:
                    if read > declared:
                        raise BodyRejected(400, "more bytes than declared")
                    if not message.get("more_body") and read < declared:
                        raise BodyRejected(400, "fewer bytes than declared")
            return message

        async def watched(message: Message) -> None:
            nonlocal started
            started = True
            await send(message)

        try:
            await app(scope, counted, watched)
        except BodyRejected as error:
            if started:
                raise
            await _answer(send, error.status, close=True)

    return gated


def _read_head(scope: Scope) -> tuple[dict[str, str], bool, int | None]:
    """Headers, whether the length headers are unusable, and the declared length."""
    headers: dict[str, str] = {}
    lengths: set[str] = set()
    chunked = False
    for raw_name, raw_value in scope.get("headers", ()):
        name = raw_name.decode("latin-1").lower()
        value = raw_value.decode("latin-1").strip()
        headers[name] = f"{headers[name]}, {value}" if name in headers else value
        if name == "content-length":
            lengths.update(part.strip() for part in value.split(","))
        chunked = chunked or (name == "transfer-encoding" and "chunked" in value.lower())
    if not lengths:
        return headers, False, None
    only = next(iter(lengths))
    if len(lengths) > 1 or chunked or not (only.isascii() and only.isdigit()):
        return headers, True, None
    return headers, False, int(only[:19]) if len(only) <= 19 else 10**19


async def _drain(receive: Receive, limit: int, seconds: float) -> bool:
    """Read the rest away. ``False`` when it is larger or slower than allowed."""
    read = 0
    try:
        async with asyncio.timeout(seconds):
            while True:
                message = await receive()
                if message["type"] != "http.request":
                    return False
                read += len(message.get("body", b""))
                if read > limit:
                    return False
                if not message.get("more_body"):
                    return True
    except TimeoutError:
        return False


async def _answer(send: Send, status: int, *, close: bool) -> None:
    headers = [(b"content-length", b"0")]
    if close:
        headers.append((b"connection", b"close"))
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": b""})
