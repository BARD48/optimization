"""Write one record for a stream, not one for each of its pieces.

An answer that is streamed in two thousand pieces becomes two thousand lines in the trace, each
with its own time, name and overhead, and the telemetry costs more than the stream. What anybody
asks later is: how many pieces, how much, when did the first one come, when the last, and did it
end well? Those are a few numbers that can be kept while the pieces pass, and written once.
"""

from __future__ import annotations

import logging
import time
from collections.abc import (
    AsyncGenerator,
    AsyncIterable,
    Callable,
    Iterable,
    Iterator,
)
from dataclasses import dataclass
from typing import Any, TypeVar

T = TypeVar("T")
_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class StreamRecord:
    """What happened to one stream. Times are seconds since it was started.

    ``outcome`` is ``complete``, ``failed`` (the source raised ``error``) or ``aborted`` (the reader
    stopped early or was cancelled). ``first_after`` and ``last_after`` belong to the first and the
    last piece and are ``None`` without any.
    """

    name: str
    pieces: int
    size: int
    first_after: float | None
    last_after: float | None
    seconds: float
    outcome: str
    error: str | None = None


class _Meter:
    def __init__(
        self,
        name: str,
        emit: Callable[[StreamRecord], object],
        size: Callable[[Any], int],
        clock: Callable[[], float],
    ) -> None:
        self._name, self._emit, self._measure, self._clock = name, emit, size, clock
        self._start = clock()
        self._pieces = self._size = 0
        self._first: float | None = None
        self._last: float | None = None

    def passed(self, piece: Any) -> None:
        self._last = self._clock() - self._start
        if self._first is None:
            self._first = self._last
        self._pieces += 1
        self._size += self._measure(piece)

    def close(self, outcome: str, error: BaseException | None = None) -> None:
        record = StreamRecord(
            name=self._name,
            pieces=self._pieces,
            size=self._size,
            first_after=self._first,
            last_after=self._last,
            seconds=self._clock() - self._start,
            outcome=outcome,
            error=type(error).__name__ if error is not None else None,
        )
        try:
            self._emit(record)
        except Exception:  # telemetry must not break the stream
            _log.exception("the record of the stream %r was lost", self._name)


async def record_stream(
    source: AsyncIterable[T],
    emit: Callable[[StreamRecord], object],
    *,
    name: str = "stream",
    size: Callable[[T], int] = len,  # type: ignore[assignment]
    clock: Callable[[], float] = time.perf_counter,
) -> AsyncGenerator[T, None]:
    """Pass every piece of ``source`` on unchanged, and call ``emit`` once when the stream ends.

    The clock starts with the first request for a piece. Errors of the source go on to the reader.
    A reader that may stop early must close the stream, best with ``contextlib.aclosing``; then
    the source is closed as well and the record says ``aborted``. An error of ``emit`` is logged and
    does not reach the reader. One stream, one reader.
    """
    meter = _Meter(name, emit, size, clock)
    pieces = aiter(source)
    outcome, error = "aborted", None
    try:
        async for piece in pieces:
            meter.passed(piece)
            yield piece
        outcome = "complete"
    except Exception as raised:
        outcome, error = "failed", raised
        raise
    finally:
        try:
            if outcome == "aborted" and hasattr(pieces, "aclose"):
                await pieces.aclose()
        finally:
            meter.close(outcome, error)


def record_iterator(
    source: Iterable[T],
    emit: Callable[[StreamRecord], object],
    *,
    name: str = "stream",
    size: Callable[[T], int] = len,  # type: ignore[assignment]
    clock: Callable[[], float] = time.perf_counter,
) -> Iterator[T]:
    """:func:`record_stream` for ordinary iterators. Close it if you stop early."""
    meter = _Meter(name, emit, size, clock)
    pieces = iter(source)
    outcome, error = "aborted", None
    try:
        for piece in pieces:
            meter.passed(piece)
            yield piece
        outcome = "complete"
    except Exception as raised:
        outcome, error = "failed", raised
        raise
    finally:
        try:
            if outcome == "aborted" and hasattr(pieces, "close"):
                pieces.close()
        finally:
            meter.close(outcome, error)
