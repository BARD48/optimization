"""A set of keys that follows its source when the source rotates them.

A timer alone is always wrong for a while: after a rotation, valid requests fail until it fires. An
id that is not in the set is the best sign that the set is old. But anybody can invent ids, so an
unknown id may cause a reload only if the last one was long enough ago.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable, Hashable, Mapping
from typing import Generic, Self, TypeVar

KeyId = TypeVar("KeyId", bound=Hashable)
K = TypeVar("K")


class UnknownKey(LookupError):
    """The source did not have this id when it was asked last.

    ``retry_after`` is the time in seconds until an unknown id may cause the next reload.
    """

    def __init__(self, retry_after: float) -> None:
        super().__init__("no key with this id")
        self.retry_after = retry_after


class KeysUnavailable(RuntimeError):
    """There is no set that is young enough to be used, and the source cannot be asked now."""


class RotatingKeys(Generic[KeyId, K]):
    """The keys of a source by their id.

    ``load()`` returns the whole set. It runs in a task that all callers share and, whatever is
    asked for, not again for ``pause`` seconds, or ``retry_after`` if it failed. It is started

    - by an id that is not in the set; its caller waits for the result;
    - by any call when the set is older than ``refresh_after``; nobody waits for it;
    - when the set is older than ``max_age``. Then it is not used any more, so callers wait.

    If a load fails, the old set stays in use until ``max_age``. An id that the source has removed
    is therefore gone after ``max_age`` at the latest. ``clock`` must be monotonic. For coroutines
    of one event loop; not thread-safe. Use it as ``async with`` or call :meth:`aclose`.
    """

    def __init__(
        self,
        load: Callable[[], Awaitable[Mapping[KeyId, K]]],
        *,
        pause: float = 30.0,
        retry_after: float = 1.0,
        refresh_after: float = 300.0,
        max_age: float = 3600.0,
        load_timeout: float = 10.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not 0 < pause <= refresh_after <= max_age:
            raise ValueError("0 < pause <= refresh_after <= max_age is needed")
        if not (retry_after > 0 and load_timeout > 0):
            raise ValueError("retry_after and load_timeout must be above 0")
        self._load = load
        self._pause = pause
        self._retry_after = retry_after
        self._refresh_after = refresh_after
        self._max_age = max_age
        self._load_timeout = load_timeout
        self._clock = clock
        self._keys: dict[KeyId, K] = {}
        self._loaded_at: float | None = None  # when the load of the held set began
        self._not_before = float("-inf")
        self._task: asyncio.Task[None] | None = None
        self._closed = False
        #: The exception of the last load, or ``None`` if it went well.
        self.last_error: Exception | None = None

    async def get(self, key_id: KeyId) -> K:
        """The key with this id.

        Raises :class:`UnknownKey` if the source does not have it, as far as may be asked now, and
        :class:`KeysUnavailable` if no set is young enough.
        """
        if self._closed:
            raise RuntimeError("these keys were closed")
        age = self._age()
        if age < self._max_age and key_id in self._keys:
            if age >= self._refresh_after:
                self._loading()
            return self._keys[key_id]
        task = self._loading()
        if task is not None:
            await asyncio.wait({task})  # a cancelled caller does not stop it
            if self._closed:
                raise RuntimeError("these keys were closed")
        if self._age() >= self._max_age:
            raise KeysUnavailable("no usable set of keys") from self.last_error
        try:
            return self._keys[key_id]
        except KeyError:
            raise UnknownKey(max(0.0, self._not_before - self._clock())) from None

    async def aclose(self) -> None:
        """Stop a running load and wait for its end. May be called more than once."""
        self._closed = True
        if self._task is not None and not self._task.done():
            self._task.cancel()
            await asyncio.wait({self._task})
        self._keys = {}

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    def _age(self) -> float:
        return float("inf") if self._loaded_at is None else self._clock() - self._loaded_at

    def _loading(self) -> asyncio.Task[None] | None:
        """The running load, a new one if the pause is over, or ``None``."""
        if self._task is not None and not self._task.done():
            return self._task
        if self._clock() < self._not_before:
            return None
        self._task = asyncio.create_task(self._reload())
        return self._task

    async def _reload(self) -> None:
        began = self._clock()
        try:
            async with asyncio.timeout(self._load_timeout):
                keys = dict(await self._load())
        except Exception as error:
            self.last_error = error.with_traceback(None)
            self._not_before = self._clock() + self._retry_after
            return
        self.last_error = None
        self._not_before = began + self._pause
        self._keys, self._loaded_at = keys, began
