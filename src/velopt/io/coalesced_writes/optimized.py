"""Join many tiny writes into few, without letting any byte wait longer than a set time.

A program that produces its output in crumbs and sends each at once pays a system call, often a
packet, and a wake-up at the other end for a few bytes. Collecting them for a few milliseconds
costs nobody anything they can notice.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from types import TracebackType


class WriteCoalescer:
    """Collects bytes and hands them to ``send`` in order, joined.

    A send starts when ``max_bytes`` are waiting, when the oldest waiting byte is ``max_delay``
    seconds old, or on :meth:`flush`; only one runs at a time. While one runs, new bytes collect.
    ``write`` waits for the sending once ``max_bytes`` are waiting, so a slow receiver slows the
    writer down instead of filling the memory.

    Use it with ``async with``: leaving the block sends the rest, also after an error. Only a
    cancelled block gives up at once, sending included, because the receiver may be what hangs.
    Once ``send`` has failed, no further byte is sent and every call raises that error, because
    nobody knows how much of the failed piece arrived. For tasks of one event loop, not threads.
    """

    def __init__(
        self,
        send: Callable[[bytes], Awaitable[object]],
        *,
        max_bytes: int = 16 * 1024,
        max_delay: float = 0.005,
    ) -> None:
        if max_bytes < 1 or max_delay < 0:
            raise ValueError("max_bytes must be at least 1 and max_delay must not be negative")
        self._send, self._max_bytes, self._max_delay = send, max_bytes, max_delay
        self._waiting = bytearray()
        self._timer: asyncio.TimerHandle | None = None
        self._sending: asyncio.Task[None] | None = None
        self._error: Exception | None = None
        self._closed = False

    async def write(self, data: bytes | bytearray | memoryview) -> None:
        """Take ``data``; it is copied, so the caller may change its buffer afterwards."""
        self._check()
        self._waiting += data
        if len(self._waiting) >= self._max_bytes:
            await self.flush()
        elif self._waiting and self._timer is None and self._sending is None:
            loop = asyncio.get_running_loop()
            self._timer = loop.call_later(self._max_delay, self._start)

    async def flush(self) -> None:
        """Return when everything written so far has been handed over."""
        self._check()
        if self._waiting or self._sending:
            # Shielded: giving up the wait must not tear a piece in two.
            await asyncio.shield(self._start())
            self._check()

    async def aclose(self) -> None:
        """Send the rest and refuse further writes. Calling it again does nothing."""
        if self._closed:
            return
        self._closed = True
        try:
            if self._error is None and (self._waiting or self._sending):
                await self._start()  # not shielded: cancelling this ends the sending as well
        finally:
            self._stop_timer()
        if self._error is not None:
            raise self._error

    async def __aenter__(self) -> WriteCoalescer:
        return self

    async def __aexit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        if error is not None and not isinstance(error, Exception):
            await self._abandon()
            return
        try:
            await self.aclose()
        except Exception:
            if error is None:  # otherwise the first error is the one to report
                raise

    async def _abandon(self) -> None:
        self._closed = True
        self._stop_timer()
        self._waiting.clear()
        if self._sending is not None:
            self._sending.cancel()
            await asyncio.wait({self._sending})

    def _check(self) -> None:
        if self._error is not None:
            raise self._error
        if self._closed:
            raise RuntimeError("the writer is closed")

    def _stop_timer(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _start(self) -> asyncio.Task[None]:
        self._stop_timer()
        if self._sending is None:
            self._sending = asyncio.ensure_future(self._drain())
        return self._sending

    async def _drain(self) -> None:
        try:
            while self._waiting:
                piece = bytes(self._waiting)
                self._waiting.clear()
                await self._send(piece)
        except Exception as error:
            self._error = error
        except BaseException:
            self._error = RuntimeError("the sending was cancelled")
            raise
        finally:
            self._sending = None
