"""A heavy local service that runs only while somebody uses it.

A small relay listens in its place. The first connection starts the service, waits until it is
ready and is then passed on, byte for byte. When nothing has been in flight for a while, the
service is stopped, and its memory is free until the next connection.
"""

from __future__ import annotations

import asyncio
import contextlib
import socket
import subprocess
from collections.abc import AsyncIterator, Awaitable, Callable, Coroutine, Sequence
from types import TracebackType
from typing import Any

#: What a client of the relay gets if the service cannot be started: an HTTP answer that says
#: "again later". For another protocol pass that protocol's words, or nothing.
HTTP_UNAVAILABLE = (
    b"HTTP/1.1 503 Service Unavailable\r\nRetry-After: 5\r\n"
    b"Content-Length: 0\r\nConnection: close\r\n\r\n"
)
_PIECE = 64 * 1024


class ServiceUnavailable(Exception):
    """The service did not become ready. The next request starts it again, so try later."""


class OnDemandService:
    """Starts ``command(port)`` when it is needed and stops it when it is not.

    The service must listen on that port of 127.0.0.1. ``ready(port)`` says whether it can work;
    by default it can as soon as it accepts a connection. If it is not ready within
    ``start_timeout`` seconds it is ended, and everybody who waits gets
    :class:`ServiceUnavailable`. It is stopped ``idle`` seconds after the last use has ended: asked
    to end, and killed if that takes longer than ``stop_timeout``.

    There is at most one process, and only one start at a time, however many requests wait for it.
    A service that has crashed is started again by the next request. ``starts`` counts all starts.

    ``options`` go to ``subprocess.Popen``. Belongs to one event loop. Use it as an ``async with``
    block, or call :meth:`close`: after either, the process is gone.
    """

    def __init__(
        self,
        command: Callable[[int], Sequence[str]],
        *,
        idle: float = 300.0,
        start_timeout: float = 30.0,
        stop_timeout: float = 5.0,
        ready: Callable[[int], Awaitable[bool]] | None = None,
        refusal: bytes = HTTP_UNAVAILABLE,
        **options: Any,
    ) -> None:
        if idle < 0 or start_timeout <= 0 or stop_timeout < 0:
            raise ValueError("start_timeout must be positive, idle and stop_timeout not negative")
        self.idle = idle
        self.start_timeout = start_timeout
        self.stop_timeout = stop_timeout
        self.starts = 0
        self._command = command
        self._ready = ready or _accepts
        self._refusal = refusal
        self._options = {"stdin": subprocess.DEVNULL, **options}
        self._child: subprocess.Popen[bytes] | None = None
        self._port = 0
        self._in_flight = 0
        self._change: asyncio.Task[int | None] | None = None  # the start or stop now going on
        self._timer: asyncio.TimerHandle | None = None
        self._server: asyncio.Server | None = None
        self._relays: set[asyncio.Task[Any]] = set()
        self._closed = False

    @property
    def running(self) -> bool:
        """Whether the process exists now, ready or not."""
        return self._child is not None and self._child.poll() is None

    async def listen(self, host: str = "127.0.0.1", port: int = 0) -> int:
        """Open the relay and return its port. The service itself is not started by this."""
        if self._closed or self._server is not None:
            raise RuntimeError("the relay is already open or was closed")
        self._server = await asyncio.start_server(self._relay, host, port)
        return int(self._server.sockets[0].getsockname()[1])

    @contextlib.asynccontextmanager
    async def use(self) -> AsyncIterator[int]:
        """The port of the ready service, which is not stopped before the block ends.

        For callers in this process; the relay does the same for each connection.
        """
        if self._closed:
            raise ServiceUnavailable("the service was closed")
        self._in_flight += 1
        self._stop_timer()
        try:
            yield await self._ensure()
        finally:
            self._in_flight -= 1
            self._rest()

    async def _ensure(self) -> int:
        while True:
            if self._change is None:
                if self.running:
                    return self._port
                self._begin(self._start())
            change = self._change
            assert change is not None
            # Waiting this way, a caller that is cancelled does not take the start with it.
            await asyncio.wait({change})
            if change.cancelled():
                raise ServiceUnavailable("the service was closed")
            error = change.exception()
            if error is not None:
                raise ServiceUnavailable(str(error)) from error
            port = change.result()
            if port is not None:  # a start; after a stop, begin again
                return port

    def _begin(self, change: Coroutine[Any, Any, int | None]) -> None:
        self._change = asyncio.create_task(change)
        self._change.add_done_callback(self._changed)

    def _changed(self, change: asyncio.Task[int | None]) -> None:
        self._change = None
        if not change.cancelled():
            change.exception()  # looked at, also if everybody who waited has gone
        self._rest()

    def _rest(self) -> None:
        """Let the idle time begin if there is a service that nobody uses."""
        if self._in_flight or self._change or self._child is None or self._closed:
            return
        self._stop_timer()
        self._timer = asyncio.get_running_loop().call_later(self.idle, self._expire)

    def _stop_timer(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _expire(self) -> None:
        self._timer = None
        if not self._in_flight and self._change is None:
            self._begin(self._stop())

    def _launch(self, port: int) -> subprocess.Popen[bytes]:
        # Not asyncio's own way: that one needs a certain kind of loop, and a cancellation in the
        # middle of it could leave a process nobody knows of.
        self.starts += 1
        self._child = subprocess.Popen(list(self._command(port)), **self._options)
        return self._child

    async def _start(self) -> int:
        port = _free_port()
        child = self._launch(port)
        try:
            async with asyncio.timeout(self.start_timeout):
                pause = 0.01
                while not await self._ready(port):
                    if child.poll() is not None:
                        raise ServiceUnavailable(f"ended with code {child.returncode} at its start")
                    await asyncio.sleep(pause)
                    pause = min(2 * pause, 0.25)
        except TimeoutError:
            self._kill()
            raise ServiceUnavailable(f"not ready within {self.start_timeout} s") from None
        except BaseException:
            self._kill()
            raise
        self._port = port
        return port

    async def _stop(self) -> None:
        """Ask the process to end, wait, and kill it if that was not enough."""
        child = self._child
        if child is None:
            return
        try:
            child.terminate()
            async with asyncio.timeout(self.stop_timeout):
                while child.poll() is None:
                    await asyncio.sleep(0.01)
        except TimeoutError:
            return  # which goes through the kill below
        finally:
            self._kill()

    def _kill(self) -> None:
        if self._child is not None:
            self._child.kill()
            self._child.wait()
            self._child = None

    async def _relay(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        assert task is not None
        self._relays.add(task)
        try:
            try:
                async with self.use() as port:
                    await _connect_through(reader, writer, port)
            except ServiceUnavailable:
                await _refuse(reader, writer, self._refusal)
            await _hang_up(writer)  # a slow client may still be reading; the service is free
        except OSError:
            await _break_off(writer)  # one side did so; the other one is told the same way
        except asyncio.CancelledError:
            await _break_off(writer)
            if not self._closed:
                raise
        finally:
            self._relays.discard(task)

    async def close(self) -> None:
        """Close the relay, break off what is in flight and end the process. Can be repeated."""
        self._closed = True
        self._stop_timer()
        try:
            if self._server is not None:
                self._server.close()
            waiting = {*self._relays, *({self._change} if self._change else ())}
            for task in waiting:
                task.cancel()
            if waiting:
                await asyncio.wait(waiting)
            await self._stop()
        finally:
            self._kill()  # nothing is left to do here, unless this call was cancelled

    async def __aenter__(self) -> OnDemandService:
        return self

    async def __aexit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        await self.close()


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


async def _accepts(port: int) -> bool:
    try:
        # Some systems repeat a refused connection for seconds before they report it.
        async with asyncio.timeout(0.2):
            _, writer = await asyncio.open_connection("127.0.0.1", port)
    except OSError:  # which a timeout is, too
        return False
    await _hang_up(writer, 1)
    return True


async def _hang_up(writer: asyncio.StreamWriter, patience: float | None = None) -> None:
    """Close a connection once everything written has been sent, or break it off."""
    writer.close()
    try:
        async with asyncio.timeout(patience):
            await writer.wait_closed()
    except OSError:
        await _break_off(writer)


async def _break_off(writer: asyncio.StreamWriter) -> None:
    writer.transport.abort()
    # The loop closes the socket in its next round. ``wait_closed`` would not do: it raises for
    # good once a task that was waiting in it has been cancelled.
    await asyncio.sleep(0)


async def _copy(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    while data := await reader.read(_PIECE):
        writer.write(data)
        await writer.drain()
    writer.write_eof()


async def _connect_through(
    reader: asyncio.StreamReader, writer: asyncio.StreamWriter, port: int
) -> None:
    """Pass bytes both ways until the service has said everything."""
    try:
        from_service, to_service = await asyncio.open_connection("127.0.0.1", port)
    except OSError as error:
        raise ServiceUnavailable("the service does not accept connections") from error
    request = asyncio.create_task(_copy(reader, to_service))
    try:
        await _copy(from_service, writer)
    finally:
        request.cancel()
        try:
            await asyncio.gather(request, return_exceptions=True)
        finally:  # also if this relay is cancelled just now
            await _hang_up(to_service, 1)


async def _refuse(
    reader: asyncio.StreamReader, writer: asyncio.StreamWriter, refusal: bytes
) -> None:
    """Answer in place of the service. A socket closed with unread data could lose the answer."""
    with contextlib.suppress(OSError):
        async with asyncio.timeout(1):
            writer.write(refusal)
            await writer.drain()
            writer.write_eof()
            while await reader.read(_PIECE):
                continue
