"""Access tokens that are kept for as long as they are good, and fetched once for everybody.

An issuer says how long its token lives. So nobody has to fetch one for each call, and nobody has
to wait until a token is refused either: it is replaced a little before its end, by one fetch that
all callers share.
"""

from __future__ import annotations

import asyncio
import itertools
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable, Hashable
from dataclasses import dataclass, field
from typing import Generic, Self, TypeVar

K = TypeVar("K", bound=Hashable)
R = TypeVar("R")


class CredentialError(RuntimeError):
    """There is no usable token, and the reason is not an error of the fetch itself."""


class TokenRefused(Exception):
    """Raised by the caller's own code when the service did not accept the token."""


@dataclass(frozen=True, eq=False)
class Grant:
    """What the issuer answered. ``refresh`` is the value that the next fetch may use, if any."""

    secret: str = field(repr=False)
    expires_in: float
    refresh: str | None = field(default=None, repr=False)


@dataclass(frozen=True, eq=False)
class Token:
    """A token to use now. Its ``repr`` does not show the secret."""

    secret: str = field(repr=False)
    generation: int
    expires_at: float


class _Slot:
    def __init__(self) -> None:
        self.token: Token | None = None
        self.renew_at = 0.0
        self.refresh: str | None = None
        self.not_before = float("-inf")
        self.task: asyncio.Task[None] | None = None

    def running(self) -> asyncio.Task[None] | None:
        return None if self.task is None or self.task.done() else self.task


class TokenKeeper(Generic[K]):
    """The current token of each identity (an account, a tenant, a service).

    ``fetch(identity, refresh)`` gets a new :class:`Grant`; ``refresh`` is the value from the last
    grant, or ``None`` if there is none. At most one fetch runs for an identity, in a task of its
    own: a caller that is cancelled does not stop it, so a refresh value that may be used only once
    is neither used twice nor lost with its caller.

    A token is replaced ``margin`` seconds before its end, or after half of its life if that is
    later. ``fetch_timeout`` limits one fetch. If a fetch fails while the old token is still good,
    the old one is handed out and the next attempt waits ``retry_after`` seconds. ``clock`` must be
    monotonic. With more than ``max_identities``, the one not used for longest is forgotten.

    For coroutines of one event loop; not thread-safe. Use it as ``async with`` or call ``aclose``.
    """

    def __init__(
        self,
        fetch: Callable[[K, str | None], Awaitable[Grant]],
        *,
        margin: float = 60.0,
        retry_after: float = 1.0,
        fetch_timeout: float = 30.0,
        max_identities: int = 1000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not (margin >= 0 and retry_after >= 0):
            raise ValueError("margin and retry_after must not be negative")
        if not fetch_timeout > 0:
            raise ValueError("fetch_timeout must be above 0")
        if max_identities < 1:
            raise ValueError("max_identities must be at least 1")
        self._fetch = fetch
        self._margin = margin
        self._retry_after = retry_after
        self._fetch_timeout = fetch_timeout
        self._max_identities = max_identities
        self._clock = clock
        self._slots: OrderedDict[K, _Slot] = OrderedDict()
        self._generation = itertools.count(1)
        self._closed = False

    async def get(self, identity: K) -> Token:
        """A token that has not expired at this moment. Waits only if a new one is needed.

        Raises what ``fetch`` raised if no usable token is left, :class:`CredentialError` if the
        issuer's new token was already past its end, and :class:`RuntimeError` after ``aclose``.
        """
        if self._closed:
            raise RuntimeError("this keeper was closed")
        slot = self._slot(identity)
        now, token = self._clock(), slot.token
        task = slot.running()
        if token is not None and now < token.expires_at:
            paused = task is None and now < slot.not_before
            if now < slot.renew_at or paused:
                return token
        if task is None:
            task = slot.task = asyncio.create_task(self._renew(identity, slot))
            # A failure is seen here even if every caller has left by then.
            task.add_done_callback(lambda ended: ended.cancelled() or ended.exception())
        await asyncio.wait({task})  # does not cancel the task when this caller is cancelled
        if self._closed:
            raise RuntimeError("this keeper was closed")
        token = slot.token
        if token is not None and self._clock() < token.expires_at:
            return token
        if task.cancelled():
            raise CredentialError("the fetch was cancelled")
        task.result()
        raise CredentialError("the issuer's new token cannot be used: it has already expired")

    def refused(self, identity: K, token: Token) -> None:
        """Say that the service did not accept ``token``. It is not handed out again.

        Only that very token is dropped: if a newer one has replaced it meanwhile, nothing happens.
        """
        slot = self._slots.get(identity)
        if slot and slot.token is not None and slot.token.generation == token.generation:
            slot.token = None

    async def call(self, identity: K, use: Callable[[str], Awaitable[R]]) -> R:
        """``use(secret)``, and once more with a new token if it raises :class:`TokenRefused`.

        A second refusal reaches the caller. ``use`` must be safe to repeat after a refusal.
        """
        token = await self.get(identity)
        try:
            return await use(token.secret)
        except TokenRefused:
            self.refused(identity, token)
        return await use((await self.get(identity)).secret)

    async def aclose(self, grace: float = 5.0) -> None:
        """Forget all tokens. Running fetches get ``grace`` seconds to end, then are cancelled."""
        self._closed = True
        running = {task for slot in self._slots.values() if (task := slot.running())}
        try:
            if running:
                await asyncio.wait(running, timeout=grace)
        finally:
            for task in running:
                task.cancel()
            if running:
                await asyncio.wait(running)
            self._slots.clear()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    def _slot(self, identity: K) -> _Slot:
        slot = self._slots.get(identity)
        if slot is None:
            slot = self._slots[identity] = _Slot()
            if len(self._slots) > self._max_identities:
                for other, old in self._slots.items():
                    if old is not slot and old.running() is None:
                        del self._slots[other]
                        break
        self._slots.move_to_end(identity)
        return slot

    async def _renew(self, identity: K, slot: _Slot) -> None:
        began = self._clock()  # the life counts from here: the answer may have been under way long
        try:
            async with asyncio.timeout(self._fetch_timeout):
                grant = await self._fetch(identity, slot.refresh)
        except Exception:
            slot.not_before = self._clock() + self._retry_after
            raise
        slot.not_before = float("-inf")
        if grant.refresh is not None:  # without a new value the old one stays valid
            slot.refresh = grant.refresh
        slot.renew_at = began + grant.expires_in - min(self._margin, grant.expires_in / 2)
        slot.token = Token(grant.secret, next(self._generation), began + grant.expires_in)
