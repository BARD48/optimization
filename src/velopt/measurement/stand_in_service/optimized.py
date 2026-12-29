"""A stand-in for a remote service: it takes time, refuses above its limits and fails on demand.

Call :meth:`StandInService.handle` from the same program, or start the small HTTP front and give its
address to the client that is under test.
"""

from __future__ import annotations

import asyncio
import math
import random
import time
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from http import HTTPStatus
from typing import NamedTuple


class ServiceReply(NamedTuple):
    status: int
    body: bytes
    retry_after: int | None = None


@dataclass(frozen=True)
class ServiceCounts:
    """What became of the requests received, and the most that were being worked on at once."""

    received: int = 0
    answered: int = 0
    failed: int = 0
    over_concurrency: int = 0
    over_rate: int = 0
    cancelled: int = 0
    most_at_once: int = 0


class StandInService:
    """Answers with ``answer(body)`` after ``latency`` seconds, within the limits.

    More than ``concurrency`` requests at once are refused with 503, and more than ``per_window``
    accepted ones in any ``window`` seconds with 429 and the time to wait. A share ``failure_rate``
    of the others ends in 500. ``latency`` may be a function that draws from the generator it is
    given. The fate of the n-th request depends on ``seed`` and n only, not on timing.
    """

    def __init__(
        self,
        answer: Callable[[bytes], bytes],
        *,
        latency: float | Callable[[random.Random], float] = 0.05,
        concurrency: int | None = None,
        per_window: int | None = None,
        window: float = 60.0,
        failure_rate: float = 0.0,
        seed: int = 0,
        max_body: int = 1 << 20,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[object]] = asyncio.sleep,
    ) -> None:
        if any(limit is not None and limit < 1 for limit in (concurrency, per_window)):
            raise ValueError("a limit must be at least 1; None means no limit")
        if window <= 0 or max_body < 0 or not 0 <= failure_rate <= 1:
            raise ValueError("window > 0, max_body >= 0 and a failure_rate from 0 to 1 are needed")
        if not callable(latency) and latency < 0:
            raise ValueError("latency must not be negative")
        self._answer, self._latency, self._sleep = answer, latency, sleep
        self._concurrency, self._per_window, self._window = concurrency, per_window, window
        self._failure_rate, self._seed, self._max_body = failure_rate, seed, max_body
        self._clock = clock
        self._accepted: deque[float] = deque()
        self._in_flight = 0
        self._counts = ServiceCounts()
        self._server: asyncio.Server | None = None
        self._connections: set[asyncio.Task[None]] = set()

    @property
    def counts(self) -> ServiceCounts:
        return self._counts

    def _count(self, name: str) -> None:
        self._counts = replace(self._counts, **{name: getattr(self._counts, name) + 1})

    async def handle(self, body: bytes) -> ServiceReply:
        """One request. Refusals come at once, answers and failures after the latency."""
        self._count("received")
        chance = random.Random(f"{self._seed}:{self._counts.received}")
        if self._concurrency is not None and self._in_flight >= self._concurrency:
            self._count("over_concurrency")
            return ServiceReply(503, b"too many requests at once")
        if self._per_window is not None:
            now = self._clock()
            while self._accepted and now - self._accepted[0] >= self._window:
                self._accepted.popleft()
            if len(self._accepted) >= self._per_window:
                self._count("over_rate")
                wait = max(1, math.ceil(self._accepted[0] + self._window - now))
                return ServiceReply(429, b"too many requests", retry_after=wait)
            self._accepted.append(now)
        self._in_flight += 1
        most = max(self._counts.most_at_once, self._in_flight)
        self._counts = replace(self._counts, most_at_once=most)
        try:
            fails = chance.random() < self._failure_rate
            await self._sleep(self._latency(chance) if callable(self._latency) else self._latency)
            reply = ServiceReply(500, b"failed") if fails else ServiceReply(200, self._answer(body))
        except asyncio.CancelledError:
            self._count("cancelled")
            raise
        finally:
            self._in_flight -= 1
        self._count("failed" if fails else "answered")
        return reply

    async def start(self, port: int = 0) -> str:
        """Listen on this computer only and return the address. Any path and method will do."""
        if self._server is not None:
            raise RuntimeError("the service is already listening")
        self._server = await asyncio.start_server(
            self._connection, "127.0.0.1", port, start_serving=False
        )
        address = f"http://127.0.0.1:{self._server.sockets[0].getsockname()[1]}"
        await self._server.start_serving()
        return address

    async def aclose(self) -> None:
        """Stop listening and end open connections, also those that wait for an answer."""
        server, self._server = self._server, None
        if server is None:
            return
        server.close()
        for task in self._connections:
            task.cancel()
        await asyncio.gather(*self._connections, return_exceptions=True)
        await server.wait_closed()

    async def __aenter__(self) -> StandInService:
        return self

    async def __aexit__(self, *error: object) -> None:
        await self.aclose()

    async def _connection(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        assert task is not None
        self._connections.add(task)
        try:
            while self._server is not None and await self._exchange(reader, writer):
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            return  # The client went away, as clients do.
        except asyncio.CancelledError:
            if self._server is not None:
                raise
            # aclose() asked for it. Some versions of asyncio log a cancelled connection as a fault,
            # so it ends like any other.
        finally:
            self._connections.discard(task)
            writer.close()

    async def _exchange(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> bool:
        """One request and its answer. False ends the connection."""
        try:
            head = await reader.readuntil(b"\r\n\r\n")
        except asyncio.LimitOverrunError:
            return self._send(writer, ServiceReply(431, b"headers too large"), keep=False)
        first, *lines = head.decode("latin-1").split("\r\n")
        headers = {
            name.strip().lower(): value.strip()
            for name, _, value in (line.partition(":") for line in lines if line)
        }
        if "transfer-encoding" in headers:
            return self._send(writer, ServiceReply(411, b"send a Content-Length"), keep=False)
        length = headers.get("content-length", "0")
        if len(first.split()) != 3 or not (length.isascii() and length.isdigit()):
            return self._send(writer, ServiceReply(400, b"malformed request"), keep=False)
        if int(length) > self._max_body:
            return self._send(writer, ServiceReply(413, b"body too large"), keep=False)
        if headers.get("expect", "").lower() == "100-continue":
            writer.write(b"HTTP/1.1 100 Continue\r\n\r\n")
        reply = await self.handle(await reader.readexactly(int(length)))
        keep = first.endswith("HTTP/1.1") and headers.get("connection", "").lower() != "close"
        return self._send(writer, reply, keep=keep)

    @staticmethod
    def _send(writer: asyncio.StreamWriter, reply: ServiceReply, *, keep: bool) -> bool:
        head = f"HTTP/1.1 {reply.status} {HTTPStatus(reply.status).phrase}\r\n"
        head += f"Content-Length: {len(reply.body)}\r\n"
        if reply.retry_after is not None:
            head += f"Retry-After: {reply.retry_after}\r\n"
        if not keep:
            head += "Connection: close\r\n"
        writer.write(head.encode("ascii") + b"\r\n" + reply.body)
        return keep
