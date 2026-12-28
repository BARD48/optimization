"""Hold a small body so that it can be sent again, and let a large one stream through once.

A request that fails can be repeated only if its body still exists. Holding every body makes all
of them repeatable at the price of the largest one in memory; streaming every body makes none of
them so. Most bodies are small, and for those holding costs next to nothing.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Iterable, Iterator
from types import TracebackType
from typing import Protocol

_BLOCK = 1 << 16


class ReadableBody(Protocol):
    def read(self, size: int, /) -> bytes: ...


class BodyNotReplayable(RuntimeError):
    """The body was too large to hold and its source is used up. It must be made anew."""


class ReplayableBody:
    """The bytes of ``source``, readable again and again if there are at most ``limit`` of them.

    ``source`` is a file or another object with ``read(size)``, or an iterable of ``bytes``.
    Creating it reads from ``source`` until the end or until more than ``limit`` bytes are there,
    so afterwards ``replayable`` is a fact, not a hope. ``length`` is the size if it is known.
    Iterate over the object to send it. A body above the limit streams through once; starting a
    second time raises :class:`BodyNotReplayable` before any byte is sent.

    The source is closed, if it can be, as soon as it is used up, and by :meth:`close`. A held
    body never changes and may be read by several threads; a streamed one has a single reader.
    """

    def __init__(self, source: ReadableBody | Iterable[bytes], *, limit: int = 1 << 20) -> None:
        if limit < 0:
            raise ValueError("limit must not be negative")
        self._source = source
        self._rest = _pieces(source)
        self._held: deque[bytes] = deque()
        self._started = False
        self.length: int | None = None
        size = 0
        try:
            for piece in self._rest:
                self._held.append(piece)
                size += len(piece)
                if size > limit:
                    return
        except BaseException:
            self.close()
            raise
        self.length = size
        self.close()

    @property
    def replayable(self) -> bool:
        return self.length is not None

    def __iter__(self) -> Iterator[bytes]:
        """Start sending from the first byte."""
        if self.replayable:
            return iter(self._held)
        if self._started:
            raise BodyNotReplayable("this body was streamed once and is too large to be held")
        self._started = True
        return self._stream()

    def _stream(self) -> Iterator[bytes]:
        try:
            while self._held:
                yield self._held.popleft()  # what was sent need not be kept
            yield from self._rest
        finally:
            self.close()

    def close(self) -> None:
        """Close the source. A held body stays readable."""
        close = getattr(self._source, "close", None)
        if close is not None:
            close()

    def __enter__(self) -> ReplayableBody:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.close()


def _pieces(source: ReadableBody | Iterable[bytes]) -> Iterator[bytes]:
    """The non-empty pieces of either kind of source, safe from changes by whoever made them."""
    read = getattr(source, "read", None)
    for piece in source if read is None else _blocks(read):  # type: ignore[union-attr]
        if piece:
            yield bytes(piece)


def _blocks(read: Callable[[int], bytes | None]) -> Iterator[bytes]:
    while piece := read(_BLOCK):
        yield piece
    if piece is None:
        raise BlockingIOError("the source is non-blocking and has no data yet")
