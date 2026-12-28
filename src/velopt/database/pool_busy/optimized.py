"""Wait a limited time for a connection, and tell "busy" from "down".

An empty pool makes callers wait. Waiting for ever turns a short peak into a standstill, and a
time limit alone gives an error that looks like a failure, so clients retry at once and alarms
go off. The two cases need different answers: a pool that is full but works should say "come back
in a moment", and a server that does not answer is a failure. What tells them apart is when the
pool last did something useful.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, AsyncExitStack, asynccontextmanager
from typing import TypeVar

C = TypeVar("C")


class Busy(Exception):
    """All connections are in use, and work is being done. ``retry_after`` is in seconds.

    For a web service this is status 503 or 429 with a ``Retry-After`` header, not an alarm.
    """

    def __init__(self, retry_after: float) -> None:
        super().__init__(f"all connections are in use; try again in {retry_after:g} s")
        self.retry_after = retry_after


class Down(Exception):
    """No connection was to be had, and none has worked for a while. This one is an alarm."""


class LastSuccess:
    """When the pool was last known to work. Keep one for each pool, shared by all callers."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._at: float | None = None

    def mark(self) -> None:
        self._at = self._clock()

    def within(self, seconds: float) -> bool:
        """Whether something worked in the last ``seconds``. ``False`` if nothing ever did."""
        return self._at is not None and self._clock() - self._at <= seconds


@asynccontextmanager
async def acquire_or_busy(
    checkout: Callable[[], AbstractAsyncContextManager[C]],
    last_success: LastSuccess,
    *,
    wait: float = 2.0,
    down_after: float = 30.0,
    retry_after: float = 1.0,
) -> AsyncIterator[C]:
    """Borrow a connection, waiting at most ``wait`` seconds for it.

    ``checkout`` opens the pool's own block, for example ``pool.connection``; the order of the
    callers is the pool's. When the time is up, :class:`Busy` is raised if a connection was
    handed out or a block ended well in the last ``down_after`` seconds, :class:`Down` if not.
    ``down_after`` must be longer than the longest work anybody does with a connection.

    An error of ``checkout`` itself, and any error of the block, is passed on as it is. A caller
    that is cancelled or gives up leaves the queue, as far as the pool's block allows that.
    """
    if wait <= 0 or down_after <= 0 or retry_after < 0:
        raise ValueError("wait and down_after must be positive, retry_after not negative")
    async with AsyncExitStack() as block:
        try:
            async with asyncio.timeout(wait) as limit:
                connection = await block.enter_async_context(checkout())
        except TimeoutError:
            if not limit.expired():
                raise  # the pool's own error, not our limit
            if last_success.within(down_after):
                raise Busy(retry_after) from None
            raise Down(f"no connection for {wait:g} s, and nothing worked lately") from None
        last_success.mark()
        yield connection
    last_success.mark()
