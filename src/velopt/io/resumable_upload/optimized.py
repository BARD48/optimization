"""Continue a broken upload from the byte the server has, instead of starting over.

The larger the file and the worse the line, the less likely it is that an upload survives in one
piece; from some size on it never does. If the receiver keeps what arrived and can say how much
that is, a broken line costs only the bytes that were on their way.
"""

from __future__ import annotations

import hashlib
import os
import re
import threading
import time
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO, Protocol

#: Lower case only, because some file systems take "A" and "a" for the same name.
_NAME = re.compile(r"[a-z0-9_-]{1,100}")
_busy: set[Path] = set()
_busy_lock = threading.Lock()


class UploadError(Exception):
    """The upload cannot go on like this."""


class WrongOffset(UploadError):
    """The part does not start where the last one ended. ``offset`` is where it has to."""

    def __init__(self, offset: int) -> None:
        super().__init__(f"the upload has {offset} bytes")
        self.offset = offset


class UploadBusy(UploadError):
    """Another part of the same upload is still arriving."""


class UploadTarget(Protocol):
    def offset(self) -> int: ...
    def append(self, offset: int, data: bytes, /) -> int: ...


class UploadSession:
    """The receiving side: one file that arrives in parts.

    The state is the partial file ``<folder>/upload-<name>.part``, and its length is the offset,
    so an upload survives a restart: create the session again with the same arguments. Sessions
    with different names are independent. In one process only one part of an upload arrives at a
    time; several processes must not receive parts of the same upload.
    """

    def __init__(
        self, folder: str | os.PathLike[str], name: str, *, size: int, sha256: str | None = None
    ) -> None:
        if not _NAME.fullmatch(name):
            raise ValueError("a name has 1 to 100 lower-case letters, digits, '-' or '_'")
        if size < 0:
            raise ValueError("size must not be negative")
        self._part = Path(folder).resolve() / f"upload-{name}.part"
        self._size, self._sha256 = size, sha256
        with open(self._part, "ab") as file:
            if file.tell() > size:
                raise UploadError(f"{file.tell()} bytes are here already, more than {size}")

    def offset(self) -> int:
        """How many bytes have arrived: where the next part has to start."""
        try:
            return self._part.stat().st_size
        except FileNotFoundError:
            raise UploadError("this upload is finished or was given up") from None

    def append(self, offset: int, data: bytes | bytearray | Iterable[bytes]) -> int:
        """Add a part that starts at ``offset``; return the new offset.

        ``data`` may be a stream. If it breaks off, its error is passed on and what had arrived
        is kept. A part that goes beyond the declared size is removed again as a whole.
        """
        with self._alone():
            have = self.offset()
            if offset != have:
                raise WrongOffset(have)
            with open(self._part, "ab") as file:
                for piece in (data,) if isinstance(data, bytes | bytearray) else data:
                    if offset + len(piece) > self._size:
                        file.truncate(have)
                        raise UploadError(f"the part goes beyond the declared {self._size} bytes")
                    offset += file.write(piece)
            return offset

    def finish(self, target: str | os.PathLike[str]) -> Path:
        """Check that all is there and rename the file to ``target``, on the same file system.

        A file with the wrong digest is deleted, because no further part could mend it.
        """
        with self._alone():
            have = self.offset()
            if have != self._size:
                raise UploadError(f"incomplete: {have} of {self._size} bytes")
            with open(self._part, "rb+") as file:
                digest = hashlib.file_digest(file, "sha256").hexdigest() if self._sha256 else None
                os.fsync(file.fileno())
            if digest != (self._sha256 and self._sha256.lower()):
                self._part.unlink()
                raise UploadError("the content does not match its digest")
            os.replace(self._part, target)
        return Path(target)

    def abort(self) -> None:
        """Give the upload up and delete what arrived."""
        with self._alone():
            self._part.unlink(missing_ok=True)

    @contextmanager
    def _alone(self) -> Iterator[None]:
        with _busy_lock:
            if self._part in _busy:
                raise UploadBusy("another request is working on this upload")
            _busy.add(self._part)
        try:
            yield
        finally:
            with _busy_lock:
                _busy.discard(self._part)


def _pause(failures: int) -> None:
    time.sleep(min(30.0, 0.25 * 2**failures))


def resume_upload(
    source: BinaryIO,
    size: int,
    target: UploadTarget,
    *,
    part_bytes: int = 1 << 20,
    attempts: int = 5,
    pause: Callable[[int], object] = _pause,
) -> None:
    """The sending side: send ``size`` bytes of a seekable file, from where ``target`` is.

    After a ``ConnectionError``, ``TimeoutError`` or :class:`WrongOffset` it asks for the offset
    again and goes on from there. It gives up, with the last error, after ``attempts`` failures in
    a row without any progress. ``pause(failures)`` waits before the next try.
    """
    if part_bytes < 1 or attempts < 1:
        raise ValueError("part_bytes and attempts must be at least 1")
    failures, best = 0, -1
    while True:
        try:
            offset = target.offset()
            if offset > best:
                failures, best = 0, offset
            while offset < size:
                source.seek(offset)
                data = source.read(min(part_bytes, size - offset))
                if not data:
                    raise UploadError(f"the source ends after {offset} of {size} bytes")
                offset = target.append(offset, data)
            return
        except (ConnectionError, TimeoutError, WrongOffset):
            failures += 1
            if failures >= attempts:
                raise
            pause(failures)
