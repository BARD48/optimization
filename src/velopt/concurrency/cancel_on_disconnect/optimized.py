"""Stop the work for a client that has left, without asking again and again whether it is there.

An ASGI server hands messages to a handler through ``receive()``. Once the request body has been
read, only one message can still come: the client has left. So one task may simply wait for it
beside the work, and end the work when it arrives.
"""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any, TypeVar

T = TypeVar("T")

Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]

_LEFT = ("http.disconnect", "websocket.disconnect")


class ClientGone(Exception):
    """The client left before the answer was ready. There is nobody to answer."""


class ClientChannel:
    """The messages of one client, with one reader at a time.

    Call it like the ``receive`` it wraps: ``message = await client()``. A second reader at the same
    time would take messages away from the first, so it gets a ``RuntimeError``. After the client
    has left, every read returns the disconnect message again. For one event loop.
    """

    def __init__(self, receive: Receive, *, most_kept: int = 16) -> None:
        """``most_kept`` messages at most are held for the next reader; then reading stops."""
        if most_kept < 1:
            raise ValueError("most_kept must be at least 1")
        self._receive = receive
        self._most_kept = most_kept
        self._kept: deque[Message] = deque()
        self._goodbye: Message | None = None
        self._reading = False

    @property
    def left(self) -> bool:
        """Whether the disconnect has been seen. ``False`` only means that nobody saw it yet."""
        return self._goodbye is not None

    async def __call__(self) -> Message:
        """Return the next message: first those that were kept, then new ones."""
        if self._reading:
            raise RuntimeError("another task is reading from this client")
        return self._kept.popleft() if self._kept else await self._read()

    async def gone(self) -> None:
        """Wait until the client has left. Any other message is kept for the next reader."""
        while self._goodbye is None:
            if len(self._kept) >= self._most_kept:
                await asyncio.Event().wait()  # nobody reads: hold the sender back, not the data
            message = await self._read()
            if self._goodbye is None:
                self._kept.append(message)

    async def _read(self) -> Message:
        if self._goodbye is not None:
            return self._goodbye
        if self._reading:
            raise RuntimeError("another task is reading from this client")
        self._reading = True
        try:
            message = await self._receive()
        finally:
            self._reading = False
        if message["type"] in _LEFT:
            self._goodbye = message
        return message


async def run_while_connected(
    client: ClientChannel, work: Callable[[], Awaitable[T]], *, must_finish: bool = False
) -> T:
    """Return ``await work()``, or raise :class:`ClientGone` when the client leaves before the end.

    Read the request body first: meanwhile this function is the only reader of ``client``. The work
    is then cancelled once, and this function waits until it has ended. With ``must_finish``, for
    work with effects, it runs to its end and only its result is dropped; if it fails, its error is
    raised, because somebody should know. If the client is known to have left already, the work is
    not started.

    An error of the channel itself is treated like a departure and then raised. A cancellation of
    the caller cancels the work, with or without ``must_finish``, and is raised once it has ended.
    """
    if client.left:
        raise ClientGone("the client had left before the work began")
    working = asyncio.ensure_future(work())
    watching = asyncio.ensure_future(client.gone())
    try:
        await asyncio.wait({working, watching}, return_when=asyncio.FIRST_COMPLETED)
        in_time = working.done()
        if must_finish and not in_time:
            await asyncio.wait({working})
    finally:
        await _end(working, watching)
    if in_time:
        return working.result()
    error = None if working.cancelled() else working.exception()
    if must_finish and error is not None:
        raise error
    watching.result()  # raises if it was the channel that failed
    raise ClientGone("the client left before the answer was ready") from error


async def _end(*tasks: asyncio.Future[Any]) -> None:
    """Cancel each once and wait for all, also if the caller is cancelled in the meantime."""
    for task in tasks:
        task.cancel()
    held_back = None
    while running := [task for task in tasks if not task.done()]:
        try:
            await asyncio.wait(running)
        except asyncio.CancelledError as error:
            held_back = error
    for task in tasks:
        if not task.cancelled():
            task.exception()  # seen: the event loop need not report it
    if held_back is not None:
        raise held_back
