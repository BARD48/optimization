"""Keep only the end of a stream: enough for its trailer, however long the stream gets."""

from __future__ import annotations


class TailTooShort(LookupError):
    """The answer lies in a part of the stream that was not kept."""


class TailBuffer:
    """Remembers the last ``size`` bytes of a stream that arrives in chunks of any length.

    Feed every chunk, then read :attr:`tail` or ask for the text behind the last marker. What was
    dropped is never guessed: a question it could decide raises :class:`TailTooShort`.

    It holds at most twice ``size`` bytes between calls, and copies what it keeps, so large chunks
    are not kept alive. For one thread or task at a time; it does not wait.
    """

    __slots__ = ("_kept", "_size", "_total")

    def __init__(self, size: int) -> None:
        if size < 1:
            raise ValueError(f"size must be at least 1, not {size}")
        self._size = size
        self._total = 0
        self._kept = bytearray()

    def feed(self, chunk: bytes | bytearray | memoryview) -> None:
        """Take the next chunk. An empty one is fine."""
        self._total += len(chunk)
        if len(chunk) >= self._size:
            self._kept[:] = chunk[-self._size :]
            return
        self._kept += chunk
        # Shifting on every chunk would copy the tail again and again; do it when it has doubled.
        if len(self._kept) > 2 * self._size:
            del self._kept[: -self._size]

    @property
    def total(self) -> int:
        """How many bytes were fed."""
        return self._total

    @property
    def tail(self) -> bytes:
        """The last ``size`` bytes, or the whole stream if it was not longer."""
        return bytes(self._kept[-self._size :])

    @property
    def complete(self) -> bool:
        """Whether :attr:`tail` is the whole stream."""
        return self._total <= self._size

    def after_last(self, marker: bytes) -> bytes | None:
        """Return what follows the last ``marker`` of the stream, or ``None`` if it has none.

        The answer is the same as if the whole stream had been kept. If the marker is not in the
        tail, and the stream was longer than the tail, it cannot be known whether the trailer is too
        long or missing: :class:`TailTooShort` is raised. ``ValueError`` for an empty marker.
        """
        if not marker:
            raise ValueError("the marker is empty")
        tail = self.tail
        at = tail.rfind(marker)
        if at >= 0:
            return tail[at + len(marker) :]
        if self.complete:
            return None
        raise TailTooShort(f"{marker!r} is not in the last {self._size} of {self._total} bytes")
