"""One session for each endpoint and identity, used by all calls until the server forgets it.

Some protocols begin with an exchange: version, abilities, sign-in. The server answers with a
session, and each later request names it. Code that does this again for every call pays for several
round trips where one would do, and leaves sessions behind on the server.
"""

from __future__ import annotations

import asyncio
import logging
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from types import TracebackType
from typing import Generic, TypeVar

S = TypeVar("S")
R = TypeVar("R")
Key = tuple[str, str]

_log = logging.getLogger(__name__)


class SessionUnknown(Exception):
    """To be raised by a request if the server answers that it does not know the session.

    The server has done nothing in that case, which is why the request may be sent again. Do not
    raise it for anything else.
    """


class SessionNotKept(RuntimeError):
    """The server did not know the session, and not the next one either.

    A usual reason: several servers behind one address that do not share their sessions.
    """


class _Slot(Generic[S]):
    """The place of one session. The task agrees on it and then holds it as its result."""

    def __init__(self, opening: asyncio.Task[S]) -> None:
        self.opening = opening
        self.users = 0


class SessionKeeper(Generic[S]):
    """Calls that share the session of their endpoint and identity.

    ``open(endpoint, identity)`` does the exchange and returns the session, ``close(session)``
    ends it. ``identity`` names on whose behalf the session exists; it is a part of the key, so a
    session never serves two identities.

    At most ``max_sessions`` exist at a time. For one more, the session whose last call began
    longest ago is closed first; one that is in use is never closed. If all are in use, the call
    waits. For one event loop, not for several threads. Use it with ``async with``, or call
    :meth:`aclose`.
    """

    def __init__(
        self,
        open: Callable[[str, str], Awaitable[S]],
        close: Callable[[S], Awaitable[object]],
        *,
        max_sessions: int = 100,
    ) -> None:
        if max_sessions < 1:
            raise ValueError("max_sessions must be at least 1")
        self._open = open
        self._close = close
        self._max_sessions = max_sessions
        self._slots: OrderedDict[Key, _Slot[S]] = OrderedDict()  # the last one was used last
        self._changed = asyncio.Event()  # a session is idle or gone, or the keeper is closed
        self._calls = 0
        self._closed = False

    async def call(self, endpoint: str, identity: str, request: Callable[[S], Awaitable[R]]) -> R:
        """The result of ``request(session)``.

        The first call opens the session, and calls that come meanwhile wait for the same one. If
        that fails, all of them get the error, and the next call tries again. When ``request``
        raises :class:`SessionUnknown`, a new session is opened, once for all calls that were
        refused, and the request is sent once more. Raises :class:`SessionNotKept` if that is
        refused too. Any other error passes through; the request may have had an effect, so it is
        not repeated, and the session stays.
        """
        key = (endpoint, identity)
        refused: SessionUnknown | None = None
        self._calls += 1
        try:
            for _ in range(2):
                slot = await self._slot(key)
                slot.users += 1
                try:
                    if not slot.opening.done():
                        # a caller that is cancelled here does not take the task along
                        await asyncio.wait((slot.opening,))
                    session = slot.opening.result()
                    try:
                        return await request(session)
                    except SessionUnknown as error:
                        refused = error
                        self._drop(key, slot)
                finally:
                    slot.users -= 1
                    if not slot.users:
                        self._changed.set()
            raise SessionNotKept("the server did not know two sessions in a row") from refused
        finally:
            self._calls -= 1
            if not self._calls:
                self._changed.set()

    async def aclose(self) -> None:
        """Wait for the running calls, then close all sessions. Later calls raise ``RuntimeError``.

        Calls that still wait for a free place are refused at once.
        """
        self._closed = True
        self._changed.set()
        while self._calls:
            self._changed.clear()
            await self._changed.wait()
        slots = list(self._slots.values())
        self._slots.clear()
        await asyncio.gather(*(self._end(slot) for slot in slots))

    async def __aenter__(self) -> SessionKeeper[S]:
        return self

    async def __aexit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        await self.aclose()

    async def _slot(self, key: Key) -> _Slot[S]:
        """The slot of this key, or a new one as soon as there is room."""
        while True:
            if self._closed:
                raise RuntimeError("the session keeper is closed")
            if (slot := self._slots.get(key)) is not None:
                self._slots.move_to_end(key)
                return slot
            if len(self._slots) < self._max_sessions:
                return self._begin(key, None)
            for other, slot in self._slots.items():
                if not slot.users and slot.opening.done():
                    return self._begin(key, self._slots.pop(other))
            self._changed.clear()
            await self._changed.wait()

    def _begin(self, key: Key, instead_of: _Slot[S] | None) -> _Slot[S]:
        slot = _Slot(asyncio.create_task(self._start(key, instead_of)))
        self._slots[key] = slot
        slot.opening.add_done_callback(lambda _: self._started(key, slot))
        return slot

    async def _start(self, key: Key, instead_of: _Slot[S] | None) -> S:
        if instead_of is not None:  # first, so that there is never one too many
            await self._end(instead_of)
        return await self._open(*key)

    def _started(self, key: Key, slot: _Slot[S]) -> None:
        if slot.opening.cancelled() or slot.opening.exception() is not None:
            self._drop(key, slot)
        self._changed.set()

    def _drop(self, key: Key, slot: _Slot[S]) -> None:
        """Forget this session, unless another call has already put a new one in its place."""
        if self._slots.get(key) is slot:
            del self._slots[key]
            self._changed.set()

    async def _end(self, slot: _Slot[S]) -> None:
        try:
            session = await slot.opening
        except Exception:  # there is no session, and the callers have the error
            return
        try:
            await self._close(session)
        except Exception:
            _log.warning("a session could not be closed", exc_info=True)
