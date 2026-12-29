"""A relay between a system under test and a real service that costs money or is shared.

A request is forwarded only if the caller's check says that it holds synthetic test data, its
operation is on the list, the relay has not stopped and the budget is not used up. The place in
the budget is taken on disk before the call. Answers are stored and can be replayed later.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import hashlib
import json
import logging
import os
import tempfile
from collections.abc import AsyncIterator, Awaitable, Callable, Collection, Mapping
from dataclasses import dataclass, field, replace
from http import HTTPStatus
from pathlib import Path
from typing import Any

_log = logging.getLogger(__name__)

# The only headers of an answer that are stored; anything else may name a session or an account.
_KEPT_HEADERS = frozenset({"content-type", "retry-after"})
_SECRET_WORDS = ("auth", "cookie", "key", "secret", "token", "password", "credential")
_STOP_FILE = "STOPPED"


@dataclass(frozen=True)
class RelayRequest:
    """``path`` is the path as sent, with its query if it has one. ``repr`` shows neither the
    query, the headers nor the body, so that logging a request cannot leak them.
    """

    method: str
    path: str
    headers: Mapping[str, str] = field(default_factory=dict)
    body: bytes = b""

    def __repr__(self) -> str:
        return f"RelayRequest({self.method!r}, {self.path.partition('?')[0]!r})"


@dataclass(frozen=True)
class RelayReply:
    """``source`` is ``service``, ``recording``, ``stand-in``, ``error`` (the call failed) or
    ``missing`` (no recording fits); ``reason`` says more for the last three.
    """

    status: int
    body: bytes = field(default=b"", repr=False)
    headers: Mapping[str, str] = field(default_factory=dict)
    source: str = "service"
    reason: str = ""


Forward = Callable[[RelayRequest], Awaitable[RelayReply]]


def _key(request: RelayRequest) -> str:
    """Method, path and digest of the body. The path enters as a digest only, never as text."""
    parts = (request.method.upper(), request.path, hashlib.sha256(request.body).hexdigest())
    return hashlib.sha256("\0".join(parts).encode()).hexdigest()


def _secrets(request: RelayRequest) -> list[str]:
    """Values that must not appear in a stored answer, the longest first."""
    values = []
    for name, value in request.headers.items():
        if any(word in name.lower() for word in _SECRET_WORDS):
            values += [value, *value.split()]
    for pair in request.path.partition("?")[2].split("&"):
        values.append(pair.partition("=")[2])
    return sorted({v for v in values if len(v) >= 8}, key=len, reverse=True)


def _write_whole(path: Path, data: bytes) -> None:
    """Readers see the old content or the new one, never a part."""
    handle, name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        os.replace(name, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(name)
        raise


def _records(store: Path) -> list[tuple[int, dict[str, Any]]]:
    """Every slot that was taken, in order. An empty record is a call without a stored answer."""
    found = []
    for path in store.glob("*.json"):
        if path.stem.isdigit():
            try:
                record = json.loads(path.read_bytes())
            except (ValueError, OSError):
                record = {}
            found.append((int(path.stem), record if isinstance(record, dict) else {}))
    return sorted(found, key=lambda item: item[0])


def _failed(status: int | None) -> bool:
    return status is None or status == 429 or status >= 500


class GuardedRelay:
    """Forward marked, allowed requests to ``forward``, at most ``budget`` times per ``store``.

    ``store`` is a folder that belongs to one series of runs. Each call takes a numbered file in
    it before it is sent, so the count survives restarts, crashes and several processes. Leave
    the files alone: without the newest ones, the next object counts their calls as not made.

    ``is_synthetic`` must judge the whole request, headers and path included; if it raises, the
    request is not sent. ``allowed`` holds pairs of method and exact path. ``forward`` must not
    follow redirects or retry by itself. Calls start at least ``min_interval`` seconds apart.

    The relay stops for good on status 401, 402 or 403 and after ``max_failures`` failures in a
    row (no answer, 429 or 5xx). The stop is a file, ``STOPPED``, that only a person removes.
    Calls that are already on their way are not called back.

    Use one object from one event loop. ``OSError`` if the store cannot be written; then nothing
    is sent.
    """

    def __init__(
        self,
        forward: Forward,
        *,
        store: Path | str,
        allowed: Collection[tuple[str, str]],
        is_synthetic: Callable[[RelayRequest], bool],
        budget: int,
        stand_in: Callable[[RelayRequest, str], RelayReply] | None = None,
        min_interval: float = 0.0,
        max_failures: int = 3,
        timeout: float = 60.0,
        sleep: Callable[[float], Awaitable[object]] = asyncio.sleep,
    ) -> None:
        if budget < 0 or max_failures < 1 or not min_interval >= 0 or not timeout > 0:
            raise ValueError("budget and interval from 0, max_failures from 1, a positive timeout")
        self._forward = forward
        self._store = Path(store)
        self._store.mkdir(parents=True, exist_ok=True)
        self._allowed = frozenset((method.upper(), path) for method, path in allowed)
        self._is_synthetic = is_synthetic
        self._budget = budget
        self._stand_in = stand_in
        self._interval = min_interval
        self._max_failures = max_failures
        self._timeout = timeout
        self._sleep = sleep
        self._next_start = 0.0
        records = _records(self._store)
        self._next_slot = records[-1][0] + 1 if records else 1
        self._failures = 0
        for _, record in records:
            status = record.get("status")
            self._failures = self._failures + 1 if _failed(status) else 0
        if self._failures >= max_failures:
            self._stop("failures in a row")

    @property
    def calls_used(self) -> int:
        """Places of the budget that are taken, by this and earlier processes."""
        return len(_records(self._store))

    @property
    def stopped(self) -> str | None:
        """Why the relay stopped, or ``None``."""
        path = self._store / _STOP_FILE
        if not path.exists():
            return None
        return path.read_text(encoding="utf-8") or "stopped"

    def _stop(self, reason: str) -> None:
        if not (self._store / _STOP_FILE).exists():
            _write_whole(self._store / _STOP_FILE, reason.encode())
            _log.error("relay stopped: %s", reason)

    def _refusal(self, request: RelayRequest) -> str:
        if (request.method, request.path) not in self._allowed:
            return "this operation is not allowed"
        try:
            marked = self._is_synthetic(request) is True
        except Exception:
            return "the check for synthetic data failed"
        return "" if marked else "not marked as synthetic data"

    def _blocked(self) -> str:
        if (reason := self.stopped) is not None:
            return f"the relay has stopped: {reason}"
        return "" if self._next_slot <= self._budget else "the budget is used up"

    def _reserve(self) -> Path | None:
        while self._next_slot <= self._budget:
            path = self._store / f"{self._next_slot:06}.json"
            self._next_slot += 1
            try:
                path.open("xb").close()
            except FileExistsError:  # taken by another process
                continue
            return path
        return None

    def _refuse(self, request: RelayRequest, reason: str) -> RelayReply:
        _log.info("not forwarded: %s %s: %s", request.method, _bare(request.path), reason)
        if self._stand_in is None:
            return RelayReply(403, f"not forwarded: {reason}".encode(), {}, "stand-in", reason)
        return replace(self._stand_in(request, reason), source="stand-in", reason=reason)

    async def handle(self, request: RelayRequest) -> RelayReply:
        """The answer of the service, or of the stand-in with the reason."""
        request = RelayRequest(
            request.method.upper(), request.path, dict(request.headers), bytes(request.body)
        )
        if reason := self._refusal(request) or self._blocked():
            return self._refuse(request, reason)
        if self._interval:
            now = asyncio.get_running_loop().time()
            start = max(now, self._next_start)
            self._next_start = start + self._interval
            await self._sleep(start - now)
        # Again: the relay may have stopped or the budget ended while this call waited.
        if reason := self._blocked():
            return self._refuse(request, reason)
        slot = self._reserve()
        if slot is None:
            return self._refuse(request, "the budget is used up")
        return await self._send(request, slot)

    async def _send(self, request: RelayRequest, slot: Path) -> RelayReply:
        record: dict[str, Any] = {
            "key": _key(request),
            "method": request.method,
            "path": _bare(request.path),
            "status": None,
        }
        _write_whole(slot, json.dumps(record).encode())
        try:
            async with asyncio.timeout(self._timeout):
                reply = await self._forward(request)
        except Exception as error:
            # The type only: a message may quote the address with its key.
            self._count(None)
            reason = f"the call failed ({type(error).__name__})"
            _log.warning("%s %s: %s", request.method, record["path"], reason)
            return RelayReply(502, reason.encode(), {}, "error", reason)
        body = reply.body
        headers = {
            name.lower(): value
            for name, value in reply.headers.items()
            if name.lower() in _KEPT_HEADERS
        }
        for secret in _secrets(request):
            body = body.replace(secret.encode(), b"[removed]")
            headers = {n: v.replace(secret, "[removed]") for n, v in headers.items()}
        record.update(status=reply.status, headers=headers, body=base64.b64encode(body).decode())
        try:
            _write_whole(slot, json.dumps(record).encode())
        finally:
            self._count(reply.status)
        return replace(reply, source="service", reason="")

    def _count(self, status: int | None) -> None:
        self._failures = self._failures + 1 if _failed(status) else 0
        if status in (401, 403):
            self._stop(f"credentials were refused (status {status})")
        elif status == 402:
            self._stop("payment is required (status 402)")
        elif self._failures >= self._max_failures:
            self._stop(f"{self._failures} failures in a row")


def _bare(path: str) -> str:
    return path.partition("?")[0]


class Replay:
    """Answer from the recordings of a ``store``; never calls anything.

    Requests fit by method, path and body. Equal requests get their answers in the order in which
    they were sent; after the last, ``missing``. Make a new object for each version that is
    compared, so that each starts at the first answer. The store is read once, here.
    """

    def __init__(self, store: Path | str) -> None:
        folder = Path(store)
        if not folder.is_dir():
            raise NotADirectoryError(str(folder))
        self._answers: dict[str, list[RelayReply]] = {}
        for _, record in _records(folder):
            status = record.get("status")
            if status is not None:
                reply = RelayReply(
                    status, base64.b64decode(record["body"]), record["headers"], "recording"
                )
                self._answers.setdefault(record["key"], []).append(reply)
        self._used: dict[str, int] = {}
        self.missing = 0

    async def handle(self, request: RelayRequest) -> RelayReply:
        key = _key(request)
        answers = self._answers.get(key, [])
        used = self._used.get(key, 0)
        if used < len(answers):
            self._used[key] = used + 1
            return answers[used]
        self.missing += 1
        reason = "all recorded answers are used" if answers else "no recording fits"
        return RelayReply(501, reason.encode(), {}, "missing", reason)


@contextlib.asynccontextmanager
async def serve_relay(
    handle: Forward, *, port: int = 0, max_body: int = 8_000_000, read_timeout: float = 30.0
) -> AsyncIterator[str]:
    """Put ``handle`` behind HTTP/1.1 on ``127.0.0.1`` and yield the address.

    One request per connection, with ``Content-Length`` only: no chunked bodies, no streaming.
    """
    tasks: set[asyncio.Task[Any]] = set()

    async def exchange(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        async with asyncio.timeout(read_timeout):
            head = (await reader.readuntil(b"\r\n\r\n")).decode("latin-1")
            first, *lines = head.split("\r\n")
            method, path, _ = first.split(" ")
            headers = {
                name.strip().lower(): value.strip()
                for name, _, value in (line.partition(":") for line in lines if line)
            }
            length = int(headers.get("content-length", "0"))
            if "transfer-encoding" in headers or not 0 <= length <= max_body:
                raise ValueError("unsupported body")
            body = await reader.readexactly(length)
        reply = await handle(RelayRequest(method, path, headers, body))
        phrase = HTTPStatus(reply.status).phrase if reply.status in set(HTTPStatus) else "Unknown"
        out = [f"HTTP/1.1 {reply.status} {phrase}"]
        out += [f"{n}: {v}" for n, v in reply.headers.items() if n.lower() in _KEPT_HEADERS]
        out += [f"Content-Length: {len(reply.body)}", "Connection: close", "", ""]
        writer.write("\r\n".join(out).encode("latin-1") + reply.body)
        await writer.drain()

    async def connection(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        assert task is not None
        tasks.add(task)
        try:
            await exchange(reader, writer)
        except (ValueError, TimeoutError, ConnectionError, asyncio.IncompleteReadError,
                asyncio.LimitOverrunError):  # fmt: skip
            pass  # not a request that is understood: the connection just ends
        except asyncio.CancelledError:
            pass  # the server is closing
        finally:
            tasks.discard(task)
            writer.close()

    server = await asyncio.start_server(connection, "127.0.0.1", port)
    try:
        yield f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}"
    finally:
        server.close()
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await server.wait_closed()
