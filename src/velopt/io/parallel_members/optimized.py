"""Write a zip archive whose members are compressed at the same time.

The members of a zip archive are compressed independently of each other; only their order in the
file is fixed. So workers compress them side by side, each into a small buffer or a work file, and
one writer puts the finished pieces into the container, in order. zlib releases Python's global
lock while it works, so threads are enough.
"""

from __future__ import annotations

import os
import shutil
import struct
import threading
import time
import zlib
from collections import deque
from collections.abc import Callable, Iterable
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import suppress
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from tempfile import SpooledTemporaryFile
from typing import IO, Any
from uuid import uuid4

Source = bytes | str | os.PathLike[str]

_PIECE = 1 << 18
#: From here on the format needs its 64 bit extension, which this module does not write.
_TOO_LARGE = 0xFFFFFFFF
_TOO_MANY = 0xFFFF
_DEFLATED, _VERSION, _UNIX, _UTF8 = 8, 20, 3 << 8, 0x800


class ArchiveTooLarge(ValueError):
    """A member or the archive reaches 4 GiB, or there are more than 65,534 members."""


class ArchiveCancelled(Exception):
    """``stop`` was set before the archive was complete. Nothing was written to the target."""


@dataclass(frozen=True)
class _Packed:
    """One compressed member. ``body`` lies in memory while it is small, else in a work file."""

    body: IO[bytes]
    crc: int
    size: int
    packed_size: int
    modified: tuple[int, ...]
    mode: int


def write_archive(
    target: str | os.PathLike[str],
    members: Iterable[tuple[str, Source]],
    *,
    workers: int | None = None,
    level: int = 6,
    buffer: int = 1 << 20,
    stop: threading.Event | None = None,
) -> None:
    """Write ``members`` to the zip archive ``target``, in the order in which they come.

    A member is its name in the archive, with ``/`` between folders, and either its content or
    the path of a file. ``members`` may be a generator: at most two members per worker are taken
    from it ahead of the writer. Each of those holds up to ``buffer`` compressed bytes in memory;
    what is larger goes to a work file next to the target.

    ``target`` appears complete or not at all. After an error, an interrupt, or when another
    thread sets ``stop`` (:class:`ArchiveCancelled`), an older target is as it was and all work
    files are gone. The call returns when its threads have ended.

    Raises :class:`ArchiveTooLarge` where the plain format ends, ``ValueError`` for a name that is
    repeated or could leave the folder it is unpacked to, and passes on errors of reading.
    """
    workers = min(8, os.cpu_count() or 1) if workers is None else workers
    if workers < 1 or buffer < 1 or not -1 <= level <= 9:
        raise ValueError("workers and buffer must be at least 1, level between -1 and 9")
    target = Path(target)
    work = target.with_name(f".{target.name}.{uuid4().hex}.tmp")
    halt = threading.Event()

    def stopped() -> bool:
        return halt.is_set() or (stop is not None and stop.is_set())

    waiting: deque[tuple[str, Future[_Packed]]] = deque()
    pool = ThreadPoolExecutor(workers, thread_name_prefix="write-archive")
    try:
        with open(work, "xb") as stream:
            container = _Container(stream)

            def write_next() -> None:
                name, future = waiting[0]
                with (packed := future.result()).body:
                    container.add(name, packed)
                waiting.popleft()

            for name, source in members:
                container.reserve(name)
                waiting.append(
                    (name, pool.submit(_pack, source, level, buffer, target.parent, stopped))
                )
                if len(waiting) >= 2 * workers:
                    write_next()
            while waiting:
                write_next()
            container.finish()
        if stopped():
            raise ArchiveCancelled
        os.replace(work, target)
    except BaseException:
        halt.set()
        raise
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
        for _, future in waiting:
            if not future.cancelled() and future.exception() is None:
                future.result().body.close()
        with suppress(FileNotFoundError):
            work.unlink()


def _pack(
    source: Source, level: int, buffer: int, folder: Path, stopped: Callable[[], bool]
) -> _Packed:
    """Compress one member, in a worker. The work file is closed, and so deleted, on any error."""
    body: Any = SpooledTemporaryFile(max_size=buffer, dir=os.fspath(folder))  # noqa: SIM115 (handed over)
    try:
        with BytesIO(source) if isinstance(source, bytes) else open(source, "rb") as stream:
            modified, mode = (1980, 1, 1, 0, 0, 0), 0o600
            if not isinstance(source, bytes):
                facts = os.fstat(stream.fileno())
                modified, mode = time.localtime(facts.st_mtime)[:6], facts.st_mode & 0xFFFF
            squeeze = zlib.compressobj(level, zlib.DEFLATED, -zlib.MAX_WBITS)
            crc = size = 0
            while piece := stream.read(_PIECE):
                if stopped():
                    raise ArchiveCancelled
                size += len(piece)
                if size >= _TOO_LARGE:
                    raise ArchiveTooLarge("a member reaches 4 GiB")
                crc = zlib.crc32(piece, crc)
                body.write(squeeze.compress(piece))
        body.write(squeeze.flush())
        packed_size = body.tell()
        body.seek(0)
        return _Packed(body, crc, size, packed_size, modified, mode)
    except BaseException:
        body.close()
        raise


class _Container:
    """The zip format around bytes that are compressed already: headers, bodies, directory."""

    def __init__(self, stream: IO[bytes]) -> None:
        self._stream = stream
        self._names: set[str] = set()
        self._directory: list[bytes] = []
        self._position = 0

    def reserve(self, name: str) -> None:
        """Refuse a name before any work is done for it."""
        if name in self._names:
            raise ValueError(f"{name!r} is in the archive already")
        if any(part in ("", ".", "..") for part in name.split("/")) or set(name) & set("\\\0:"):
            raise ValueError(f"{name!r} is not a plain relative name of a file")
        if len(name.encode()) > 0xFFFF:
            raise ValueError("the name of a member is too long")
        self._names.add(name)
        if len(self._names) >= _TOO_MANY:
            raise ArchiveTooLarge("too many members")

    def add(self, name: str, packed: _Packed) -> None:
        raw, flags = name.encode(), 0 if name.isascii() else _UTF8
        year, month, day, hour, minute, second = packed.modified
        if not 1980 <= year <= 2107:  # all that the format can say
            year, month, day, hour, minute, second = max(1980, min(2107, year)), 1, 1, 0, 0, 0
        common = struct.pack(
            "<5H3L2H",
            _VERSION,
            flags,
            _DEFLATED,
            hour << 11 | minute << 5 | second // 2,
            (year - 1980) << 9 | month << 5 | day,
            packed.crc,
            packed.packed_size,
            packed.size,
            len(raw),
            0,
        )
        self._directory.append(
            b"PK\1\2"
            + struct.pack("<H", _UNIX | _VERSION)
            + common
            + struct.pack("<3H2L", 0, 0, 0, packed.mode << 16, self._position)
            + raw
        )
        header = b"PK\3\4" + common + raw
        self._reach(len(header) + packed.packed_size)
        self._stream.write(header)
        shutil.copyfileobj(packed.body, self._stream, _PIECE)

    def finish(self) -> None:
        start, count = self._position, len(self._directory)
        directory = b"".join(self._directory)
        self._reach(len(directory))
        self._stream.write(directory)
        self._stream.write(
            struct.pack("<4s4H2LH", b"PK\5\6", 0, 0, count, count, len(directory), start, 0)
        )

    def _reach(self, more: int) -> None:
        self._position += more
        if self._position >= _TOO_LARGE:
            raise ArchiveTooLarge("the archive reaches 4 GiB")
