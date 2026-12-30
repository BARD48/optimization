"""Only the newest request may answer.

A new request cancels the one before it. As a cancelled request can still finish, or ignore the
cancellation, each one also has a number, and a result is published only if its number is still
the newest.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any, Generic, Self, TypeVar

T = TypeVar("T")


def _log(error: Exception) -> None:
    logging.getLogger(__name__).error("the newest request failed", exc_info=error)


class LatestOnly(Generic[T]):
    """Runs one request at a time for one thing: a search box, a preview, a selection.

    ``publish(result)`` is called on the event loop for the newest request only, so an older answer
    can never replace a newer one. ``on_error(error)`` hears of an error of the newest request or
    of ``publish``; without it, errors are logged. For one event loop; it is not thread-safe.
    """

    def __init__(
        self,
        publish: Callable[[T], object],
        *,
        on_error: Callable[[Exception], object] | None = None,
    ) -> None:
        self._publish = publish
        self._on_error = on_error or _log
        self._newest = 0
        self._current: asyncio.Task[None] | None = None
        self._running: set[asyncio.Task[None]] = set()
        self._closed = False

    def submit(self, work: Callable[..., Awaitable[T]], *args: Any) -> int:
        """Start ``work(*args)`` and cancel what was submitted before. Returns its number.

        It does not wait for the cleanup of the request before. ``RuntimeError`` once closed.
        """
        if self._closed:
            raise RuntimeError("closed")
        if self._current is not None:
            self._current.cancel()
        self._newest += 1
        task = asyncio.get_running_loop().create_task(self._run(self._newest, work, args))
        self._current = task
        if not task.done():
            self._running.add(task)
            task.add_done_callback(self._running.discard)
        return self._newest

    async def _run(
        self, number: int, work: Callable[..., Awaitable[T]], args: tuple[Any, ...]
    ) -> None:
        try:
            result = await work(*args)
            if number == self._newest:
                self._publish(result)
        except Exception as error:
            if number == self._newest:
                self._on_error(error)

    async def settled(self) -> None:
        """Wait until the newest request has been published or has failed, also if one follows."""
        while self._current is not None and not self._current.done():
            await asyncio.wait({self._current})

    async def aclose(self) -> None:
        """Cancel what is running, publish nothing more, and wait for all cleanups.

        A cancellation of the caller is held back until then.
        """
        self._closed = True
        self._newest += 1
        if self._current is not None:
            self._current.cancel()
        held_back = None
        while self._running:
            try:
                await asyncio.wait(self._running)
            except asyncio.CancelledError as error:
                held_back = error
        if held_back is not None:
            raise held_back

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()
