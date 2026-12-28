"""A bounded pool of byte buffers for work that needs a large scratch area again and again.

A new ``bytearray(n)`` asks the system for memory, clears it and gives it back a moment later. A
pool keeps a few of these buffers. Sizes are rounded up to powers of two, so that requests of
similar size fit the same buffer.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager, suppress

_ZEROS = bytes(1 << 16)


def _power_of_two(size: int) -> int:
    """The smallest power of two that is not below ``size``."""
    return 1 << max(0, size - 1).bit_length()


class BufferPool:
    """Lends buffers of any size and keeps a bounded number of them for the next user.

    ``max_idle`` and ``max_idle_bytes`` bound what is kept while nobody uses it; the buffer that
    has been idle longest goes first. Requests above ``largest`` are served and never kept. Both
    sizes are rounded up to powers of two. The pool does not limit how many buffers are in use at
    the same time, and it never waits.

    Without ``zero`` a buffer holds whatever its last user left in it. With ``zero=True`` it comes
    cleared, as a new ``bytearray`` would.

    Safe to share between threads. Not meant to be shared between processes.
    """

    def __init__(
        self,
        *,
        smallest: int = 4096,
        largest: int = 1 << 24,
        max_idle: int = 8,
        max_idle_bytes: int = 1 << 26,
        zero: bool = False,
    ) -> None:
        if not 1 <= smallest <= largest:
            raise ValueError("sizes must satisfy 1 <= smallest <= largest")
        if max_idle < 0 or max_idle_bytes < 0:
            raise ValueError("max_idle and max_idle_bytes must not be negative")
        self._smallest = _power_of_two(smallest)
        self._largest = _power_of_two(largest)
        self._max_idle = max_idle
        self._max_idle_bytes = max_idle_bytes
        self._zero = zero
        self._idle: list[bytearray] = []  # in the order of their return
        self._idle_bytes = 0
        self._lock = threading.Lock()

    @property
    def idle(self) -> int:
        """Number of buffers kept for the next user."""
        return len(self._idle)

    @property
    def idle_bytes(self) -> int:
        """Their size altogether."""
        return self._idle_bytes

    @contextmanager
    def take(self, size: int) -> Iterator[memoryview]:
        """Lend a writable view of exactly ``size`` bytes until the ``with`` block ends.

        The view is released when the block ends, also by an exception: using it afterwards raises
        ``ValueError``. If a slice of it, or an array built on it, is still alive at that moment,
        the buffer is given up instead of pooled, so nobody else ever writes into that memory.
        """
        if size < 0:
            raise ValueError("size must not be negative")
        buffer = self._borrow(size)
        whole = memoryview(buffer)
        view = whole[:size]
        try:
            yield view
        finally:
            with suppress(BufferError):
                view.release()
                whole.release()
                buffer.pop()  # a bytearray refuses to change its length while a view of it lives
                buffer.append(0)
                self._give_back(buffer)

    def _borrow(self, size: int) -> bytearray:
        if size > self._largest:
            return bytearray(size)
        rounded = max(self._smallest, _power_of_two(size))
        with self._lock:
            for at in range(len(self._idle) - 1, -1, -1):  # the last one used is still in cache
                if len(self._idle[at]) == rounded:
                    buffer = self._idle.pop(at)
                    self._idle_bytes -= rounded
                    break
            else:
                return bytearray(rounded)
        if self._zero:
            with memoryview(buffer) as whole:
                for start in range(0, size, len(_ZEROS)):
                    end = min(size, start + len(_ZEROS))
                    whole[start:end] = _ZEROS[: end - start]
        return buffer

    def _give_back(self, buffer: bytearray) -> None:
        if len(buffer) > self._largest:
            return
        with self._lock:
            self._idle.append(buffer)
            self._idle_bytes += len(buffer)
            while len(self._idle) > self._max_idle or self._idle_bytes > self._max_idle_bytes:
                self._idle_bytes -= len(self._idle.pop(0))
