"""Start work on a probable input at the first sign that the input is nearly complete.

The speculative run is bound to a digest of its input. When the final input arrives, the result is
used only if the digest is the same; otherwise the run is cancelled and the work starts again. One
speculation runs at a time, nothing of it is shown before the input is confirmed, and when too many
of them are thrown away no new ones are started until the guesses become good again.

The work must be free of side effects: it may run for an input that never becomes real.
"""

from __future__ import annotations

import asyncio
import hashlib
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")
R = TypeVar("R")


def digest_of(value: object) -> bytes:
    """SHA-256 of bytes or text. Pass your own function for other kinds of input."""
    if isinstance(value, str):
        value = b"s" + value.encode("utf-8", "surrogatepass")
    elif isinstance(value, bytes | bytearray | memoryview):
        value = b"b" + bytes(value)
    else:
        raise TypeError("digest_of takes bytes or text; give PredictedStart a digest function")
    return hashlib.sha256(value).digest()


@dataclass(frozen=True)
class Prediction(Generic[R]):
    """The result for the final input, and whether it came from the speculative run."""

    value: R
    speculated: bool


@dataclass
class SpeculationCounts:
    started: int = 0
    used: int = 0
    discarded: int = 0
    skipped: int = 0


class PredictedStart(Generic[T, R]):
    """``propose`` a probable input, then ``confirm`` the final one. For one stream of inputs.

    ``work`` is awaited with the input. A speculation counts as discarded when its digest differs
    from the final input's, when a newer proposal replaces it or when :meth:`discard` drops it.
    While the share of bad guesses among the last ``window`` confirmations is above
    ``max_discard_share``, ``propose`` starts nothing but still compares its digest with the final
    one, so it resumes by itself. Not thread-safe: use it from one event loop.
    """

    def __init__(
        self,
        work: Callable[[T], Awaitable[R]],
        *,
        digest: Callable[[T], bytes] = digest_of,
        max_discard_share: float = 0.5,
        window: int = 20,
    ) -> None:
        if not 0 <= max_discard_share <= 1:
            raise ValueError("max_discard_share must be from 0 to 1")
        if window < 1:
            raise ValueError("window must be at least 1")
        self._work = work
        self._digest = digest
        self._most = max_discard_share
        self._outcomes: deque[bool] = deque(maxlen=window)
        self._task: asyncio.Task[R] | None = None
        self._key: bytes | None = None
        self._dropped: set[asyncio.Task[R]] = set()
        self.counts = SpeculationCounts()

    @property
    def paused(self) -> bool:
        seen = self._outcomes
        return len(seen) == seen.maxlen and seen.count(False) > self._most * len(seen)

    def propose(self, probable: T) -> bool:
        """Start the work on ``probable`` unless it runs already. Returns whether it runs now."""
        key = self._digest(probable)
        if key == self._key:
            return self._task is not None
        self._drop()
        self._key = key
        if self.paused:
            self.counts.skipped += 1
            return False
        self.counts.started += 1
        self._task = asyncio.ensure_future(self._work(probable))
        # A failure nobody asks for is not an error worth a warning.
        self._task.add_done_callback(lambda task: task.cancelled() or task.exception())
        return True

    async def confirm(self, final: T) -> Prediction[R]:
        """The result for the final input. What ``work`` raises for it is raised here.

        A speculative run that failed is repeated once on the final input. If this call is
        cancelled, the running work is cancelled and has ended before the call returns.
        """
        key = self._digest(final)
        task, guessed = self._task, self._key
        self._task = self._key = None
        if guessed is not None:
            self._outcomes.append(guessed == key)
        if task is not None and guessed != key:
            self._cancel(task)
            task = None
        if task is not None:
            await self._settle(task)
            if not task.cancelled() and task.exception() is None:
                self.counts.used += 1
                return Prediction(task.result(), True)
        fresh = asyncio.ensure_future(self._work(final))
        await self._settle(fresh)
        return Prediction(fresh.result(), False)

    async def discard(self) -> None:
        """Cancel the speculation, if any, and wait until it and earlier ones have ended."""
        self._drop()
        self._key = None
        if self._dropped:
            await asyncio.wait(set(self._dropped))

    @staticmethod
    async def _settle(task: asyncio.Task[R]) -> None:
        try:
            await asyncio.wait([task])
        except asyncio.CancelledError:
            task.cancel()
            await asyncio.wait([task])
            raise

    def _drop(self) -> None:
        if self._task is not None:
            self._cancel(self._task)
            self._task = None

    def _cancel(self, task: asyncio.Task[R]) -> None:
        self.counts.discarded += 1
        if not task.done():
            task.cancel()
            self._dropped.add(task)
            task.add_done_callback(self._dropped.discard)
