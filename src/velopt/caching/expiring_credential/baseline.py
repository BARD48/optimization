"""The usual ways: a token for every call, or one token until the service refuses it."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Hashable
from typing import Generic, TypeVar

from velopt.caching.expiring_credential.optimized import Grant, TokenRefused

K = TypeVar("K", bound=Hashable)
R = TypeVar("R")


class FetchEachTime(Generic[K]):
    """Correct and simple: every call pays for a fetch."""

    def __init__(self, fetch: Callable[[K, str | None], Awaitable[Grant]]) -> None:
        self._fetch = fetch

    async def call(self, identity: K, use: Callable[[str], Awaitable[R]]) -> R:
        return await use((await self._fetch(identity, None)).secret)

    async def aclose(self) -> None:
        """Nothing is held."""
        return


class UntilRefused(Generic[K]):
    """Keeps a token and learns from a failed call that it has expired.

    Callers that fail at the same time all fetch, each for itself.
    """

    def __init__(self, fetch: Callable[[K, str | None], Awaitable[Grant]]) -> None:
        self._fetch = fetch
        self._held: dict[K, str] = {}

    async def call(self, identity: K, use: Callable[[str], Awaitable[R]]) -> R:
        if identity not in self._held:
            self._held[identity] = (await self._fetch(identity, None)).secret
        try:
            return await use(self._held[identity])
        except TokenRefused:
            self._held[identity] = (await self._fetch(identity, None)).secret
            return await use(self._held[identity])

    async def aclose(self) -> None:
        self._held.clear()
