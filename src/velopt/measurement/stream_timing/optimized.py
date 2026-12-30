"""Time a stream where its reader feels it: the first item, the gaps between items, and the end.

One duration for a streamed answer hides whether it started late, stood still in the middle or was
just long. This wrapper hands every item on unchanged and keeps a few numbers per stream. Signs of
life without content are not items, and streams that were not read to their end are kept apart,
since their short times would make the others look better.
"""

from __future__ import annotations

import asyncio
import time
from collections import deque
from collections.abc import AsyncGenerator, AsyncIterable, Callable, Generator, Iterable
from dataclasses import dataclass
from typing import Any, Literal, TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class StreamTiming:
    """Seconds of one stream, counted from the moment it was handed to the timer.

    ``first``: until the first item, ``None`` if there was none. ``longest_gap`` and ``mean_gap``:
    from one item to the next, ``None`` with fewer than two. ``held``: the part of ``total`` in
    which the stream waited for its reader, not the reader for the stream.
    """

    outcome: Literal["complete", "abandoned", "failed"]
    items: int
    signs_of_life: int
    first: float | None
    longest_gap: float | None
    mean_gap: float | None
    held: float
    total: float


class _Watch:
    """The figures of one running stream."""

    def __init__(self, timer: StreamTimer) -> None:
        self._timer, self._clock = timer, timer._clock
        self._start = self._clock()
        self._items = self._signs = 0
        self._first = self._last = self._longest = self._held = 0.0

    def arrived(self, item: Any) -> float:
        now = self._clock()
        if not self._timer._is_item(item):
            self._signs += 1
            return now
        if self._items:
            self._longest = max(self._longest, now - self._last)
        else:
            self._first = now
        self._items += 1
        self._last = now
        return now

    def given_back(self, since: float) -> None:
        self._held += self._clock() - since

    def end(self, outcome: Literal["complete", "abandoned", "failed"]) -> None:
        gaps = self._items - 1
        timing = StreamTiming(
            outcome=outcome,
            items=self._items,
            signs_of_life=self._signs,
            first=self._first - self._start if self._items else None,
            longest_gap=self._longest if gaps > 0 else None,
            mean_gap=(self._last - self._first) / gaps if gaps > 0 else None,
            held=self._held,
            total=self._clock() - self._start,
        )
        finished = self._timer.completed if outcome == "complete" else self._timer.unfinished
        finished.append(timing)


class StreamTimer:
    """Wraps streams and remembers the timings of the last ``keep`` of each kind.

    ``completed`` holds the streams that were read to their end; ``unfinished`` those that the
    reader left (``abandoned``) or that raised (``failed``). ``is_item`` tells content from signs
    of life such as empty comments. Any number of streams may run at the same time, in threads
    or tasks.
    """

    def __init__(
        self,
        *,
        is_item: Callable[[Any], bool] = lambda item: True,
        keep: int = 1000,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        if keep < 1:
            raise ValueError("keep must be at least 1")
        self._is_item, self._clock = is_item, clock
        self.completed: deque[StreamTiming] = deque(maxlen=keep)
        self.unfinished: deque[StreamTiming] = deque(maxlen=keep)

    def timed(self, stream: Iterable[T]) -> Generator[T, None, Any]:
        """The same items, errors and end as ``stream``. The time starts with this call.

        Closing the result closes ``stream`` if that is a generator.
        """
        return self._timed(stream, _Watch(self))

    def timed_async(self, stream: AsyncIterable[T]) -> AsyncGenerator[T, None]:
        """As :meth:`timed`, for ``async for``. A cancelled reader has abandoned the stream."""
        return self._timed_async(stream, _Watch(self))

    def _timed(self, stream: Iterable[T], watch: _Watch) -> Generator[T, None, Any]:
        outcome: Literal["complete", "abandoned", "failed"] = "failed"
        source = None
        try:
            source = iter(stream)
            while True:
                try:
                    item = next(source)
                except StopIteration as stop:
                    outcome = "complete"
                    return stop.value
                since = watch.arrived(item)
                outcome = "abandoned"  # unless the reader comes back
                yield item
                outcome = "failed"
                watch.given_back(since)
        finally:
            watch.end(outcome)
            if outcome == "abandoned" and isinstance(source, Generator):
                source.close()

    async def _timed_async(
        self, stream: AsyncIterable[T], watch: _Watch
    ) -> AsyncGenerator[T, None]:
        outcome: Literal["complete", "abandoned", "failed"] = "failed"
        source = None
        try:
            source = aiter(stream)
            while True:
                try:
                    item = await anext(source)
                except StopAsyncIteration:
                    outcome = "complete"
                    return
                since = watch.arrived(item)
                outcome = "abandoned"
                yield item
                outcome = "failed"
                watch.given_back(since)
        except asyncio.CancelledError:
            outcome = "abandoned"
            raise
        finally:
            watch.end(outcome)
            if outcome == "abandoned" and isinstance(source, AsyncGenerator):
                await source.aclose()
