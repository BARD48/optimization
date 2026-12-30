"""Look at a large body where it is: in its file.

A framework has put a large request body into a temporary file. ``file.read()`` then builds a
second copy of it in memory, which cannot be given back while the work runs. A read-only memory
map takes the pages from the file instead: they are loaded on use, and the system can drop them
again when memory is short.
"""

from __future__ import annotations

import bz2
import gzip
import io
import lzma
import mmap
import os
import stat
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from typing import IO, TYPE_CHECKING, Any

if TYPE_CHECKING:
    from _typeshed import WriteableBuffer


class _ViewReader(io.RawIOBase):
    """A seekable binary file over a view, with a position of its own. Copies what is read."""

    def __init__(self, view: memoryview) -> None:
        super().__init__()
        self._view = view
        self._position = 0

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self._position

    def seek(self, offset: int, whence: int = os.SEEK_SET, /) -> int:
        start = {os.SEEK_SET: 0, os.SEEK_CUR: self._position, os.SEEK_END: len(self._view)}
        if whence not in start or start[whence] + offset < 0:
            raise ValueError("cannot seek there")
        self._position = start[whence] + offset
        return self._position

    def readinto(self, buffer: WriteableBuffer, /) -> int:
        with (
            memoryview(buffer).cast("B") as target,
            self._view[self._position : self._position + len(target)] as piece,
        ):
            count = len(piece)
            target[:count] = piece
        self._position += count
        return count


class MappedBody:
    """The whole content of a file, valid inside the ``with`` block of :func:`mapped_body`."""

    def __init__(self, view: memoryview, mapped: bool) -> None:
        #: Read-only bytes of the content. Give it to anything that takes a buffer.
        self.view = view
        #: ``True`` when the pages come from the file, ``False`` for a body held in memory.
        self.mapped = mapped

    def reader(self) -> io.RawIOBase:
        """A new seekable file over the content, for ``zipfile`` and the like."""
        return _ViewReader(self.view)


@contextmanager
def mapped_body(file: IO[bytes] | tempfile.SpooledTemporaryFile[bytes]) -> Iterator[MappedBody]:
    """Yield the whole content of ``file`` without reading it into memory.

    ``file`` is a ``SpooledTemporaryFile``, an ``io.BytesIO`` or an ordinary binary file of the
    disk. The content starts at byte 0 wherever the position is, and the position is not moved.
    Buffered writes are flushed first. Content held in memory is used as it is; an empty file
    gives an empty view; anything on disk is mapped read-only.

    Do not write to the file, and let nobody shorten it, while the block runs. On POSIX reading
    beyond a new end kills the process.

    Leaving the block releases the view and closes the mapping; the file stays open and usable.
    ``BufferError`` if something still holds a slice or another buffer of a mapping; it is then
    closed only when the last of them is dropped. When the block ends with an error, that error
    is kept and no ``BufferError`` is raised. ``TypeError`` for text and compressed files,
    ``ValueError`` for what is not a regular file, such as a pipe.
    """
    inner: Any = file
    if isinstance(file, tempfile.SpooledTemporaryFile):
        inner = file._file  # no public way asks where the content is without moving it
    if isinstance(inner, io.TextIOBase | gzip.GzipFile | bz2.BZ2File | lzma.LZMAFile):
        raise TypeError(f"the bytes of a {type(inner).__name__} are not what its file holds")
    mapping: mmap.mmap | None = None
    if isinstance(inner, io.BytesIO):
        base = inner.getbuffer()
    else:
        inner.flush()
        number = inner.fileno()
        state = os.fstat(number)
        if not stat.S_ISREG(state.st_mode):
            raise ValueError("only a regular file can be mapped")
        if state.st_size:  # an empty file cannot be mapped
            # On Windows ``mmap`` moves the position of the descriptor to 0. Put it back where
            # it was; the buffer of ``inner`` then still matches.
            position = os.lseek(number, 0, os.SEEK_CUR)
            try:
                mapping = mmap.mmap(number, 0, access=mmap.ACCESS_READ)
            finally:
                os.lseek(number, position, os.SEEK_SET)
            base = memoryview(mapping)
        else:
            base = memoryview(b"")
    view = base.toreadonly()
    try:
        yield MappedBody(view, mapping is not None)
    except BaseException:
        # A traceback keeps local views alive. The caller's error matters more than that.
        _close(view, base, mapping)
        raise
    else:
        held = _close(view, base, mapping)
        if held is not None:
            raise BufferError("a buffer of the body is still held after the block") from held


def _close(view: memoryview, base: memoryview, mapping: mmap.mmap | None) -> BufferError | None:
    """Release all that can be released, and return the first refusal."""
    refusal = None
    steps = [view.release, base.release]
    if mapping is not None:
        steps.append(mapping.close)
    for step in steps:
        try:
            step()
        except BufferError as error:
            refusal = refusal or error
    return refusal
