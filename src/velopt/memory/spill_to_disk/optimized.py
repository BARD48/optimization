"""A binary file that lives in memory up to a threshold and in a temporary file above it."""

from __future__ import annotations

import io
import os
import tempfile
from typing import IO, TYPE_CHECKING

if TYPE_CHECKING:
    from _typeshed import ReadableBuffer


class SpillLimit(ValueError):
    """The write would make the content larger than ``maximum``. Nothing of it was written."""


class SpillBuffer(io.BufferedIOBase):
    """A readable, writable, seekable binary file for an amount of data nobody knows yet.

    Up to ``threshold`` bytes stay in memory. The write that would exceed it moves everything to a
    temporary file first, once, so memory never holds more than the threshold. ``maximum`` is the
    hard limit for memory and disk together. ``folder`` is where the file goes; the default is the
    system's folder for temporary files.

    Close it, best with ``with``: that removes the file, also after an error. Use one buffer from
    one thread at a time, like any file.
    """

    def __init__(
        self,
        threshold: int = 1 << 20,
        maximum: int = 1 << 30,
        *,
        folder: str | os.PathLike[str] | None = None,
    ) -> None:
        super().__init__()
        self._file: IO[bytes] = io.BytesIO()
        self._on_disk = False
        if not 0 <= threshold <= maximum:
            raise ValueError("the limits must satisfy 0 <= threshold <= maximum")
        self._threshold = threshold
        self._maximum = maximum
        self._folder = folder

    @property
    def on_disk(self) -> bool:
        """Whether the content has moved to a temporary file."""
        return self._on_disk

    def _move_to_disk(self) -> None:
        memory = self._file
        assert isinstance(memory, io.BytesIO)
        disk = tempfile.TemporaryFile(dir=self._folder)  # noqa: SIM115 - close() closes it
        try:
            with memory.getbuffer() as content:
                disk.write(content)
            disk.seek(memory.tell())
        except BaseException:  # such as a full disk; the content in memory is still complete
            disk.close()
            raise
        self._file, self._on_disk = disk, True
        memory.close()

    def write(self, data: ReadableBuffer, /) -> int:
        """Write all of ``data`` at the current position, or raise :class:`SpillLimit`."""
        with memoryview(data) as view:
            end = self._file.tell() + view.nbytes
            if end > self._maximum:
                raise SpillLimit(f"{end} bytes are more than the maximum of {self._maximum}")
            if end > self._threshold and not self._on_disk:
                self._move_to_disk()
            self._file.write(view)
            return view.nbytes

    def read(self, size: int | None = -1, /) -> bytes:
        return self._file.read(-1 if size is None else size)

    def read1(self, size: int = -1, /) -> bytes:
        return self.read(size)

    def readline(self, size: int | None = -1, /) -> bytes:
        return self._file.readline(-1 if size is None else size)

    def seek(self, offset: int, whence: int = os.SEEK_SET, /) -> int:
        return self._file.seek(offset, whence)

    def tell(self) -> int:
        return self._file.tell()

    def flush(self) -> None:
        if not self.closed:
            self._file.flush()

    def readable(self) -> bool:
        return True

    def writable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def close(self) -> None:
        """Drop the content and remove the temporary file. Calling it again does nothing."""
        try:
            super().close()
        finally:
            self._file.close()
