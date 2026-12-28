"""Make a zip archive while it is being sent, without holding or storing it.

An archive built in memory first needs room for all of it, and the receiver waits until the last
file is compressed. The zip format does not ask for that: sizes and checksums may follow each
member, and the table of contents comes last. So the archive can leave as it grows.
"""

from __future__ import annotations

import os
import zipfile
from collections.abc import Collection, Generator, Iterable, Iterator
from contextlib import closing
from pathlib import Path, PurePosixPath

_PACKED = """
.7z .avif .br .bz2 .docx .flac .gif .gz .jar .jpeg .jpg .m4a .mkv .mov .mp3 .mp4 .odt .ogg .pdf
.png .pptx .rar .webm .webp .whl .xlsx .xz .zip .zst
"""
#: Endings of files that are compressed already, for which a second time is only work.
COMPRESSED = frozenset(_PACKED.split())

Source = str | os.PathLike[str] | Iterable[bytes]


class SourceChanged(OSError):
    """A file changed while it was being read. The archive sent so far is not complete."""


class _Outbox:
    """What the zip writer has written and nobody has taken yet. It cannot seek, on purpose."""

    def __init__(self) -> None:
        self._parts: list[bytes] = []
        self.size = 0

    def write(self, data: bytes) -> int:
        self._parts.append(bytes(data))
        self.size += len(data)
        return len(data)

    def flush(self) -> None:
        """Called by ``zipfile``. There is nothing below this to flush to."""
        return

    def take(self) -> bytes:
        data = b"".join(self._parts)
        self._parts, self.size = [], 0
        return data


def iter_zip(
    members: Iterable[tuple[str, Source]],
    *,
    stored: Collection[str] = COMPRESSED,
    block: int = 1 << 16,
) -> Iterator[bytes]:
    """Yield a zip archive of ``members``, piece by piece, each about ``block`` bytes long.

    A member is a name and either the path of a file or an iterable of ``bytes``. Members are
    opened one after the other, when their turn comes. Those whose name ends with one of
    ``stored`` are not compressed again.

    A file that shrinks, grows or is written to while it is read raises :class:`SourceChanged`.
    After any error the archive lacks its table of contents, so a receiver cannot take it for a
    complete one, provided that the connection is cut and not ended regularly. ``ValueError`` for
    a name that is empty, used twice, absolute, a folder, or leads out of the archive.
    """
    if block < 1:
        raise ValueError("block must be at least 1")
    outbox, names = _Outbox(), set[str]()
    archive = zipfile.ZipFile(outbox, "w")  # type: ignore[call-overload]
    try:
        for name, source in members:
            _check(name, names)
            packed = PurePosixPath(name).suffix.lower() not in stored
            method = zipfile.ZIP_DEFLATED if packed else zipfile.ZIP_STORED
            if isinstance(source, str | os.PathLike):
                info = zipfile.ZipInfo.from_file(source, name, strict_timestamps=False)
                pieces = _read(Path(source), block)
            else:
                info, pieces = zipfile.ZipInfo(name), (piece for piece in source)
            info.compress_type = method
            # The size is not known before the end, so leave room for one beyond 4 GiB.
            with archive.open(info, "w", force_zip64=True) as member, closing(pieces):
                for piece in pieces:
                    member.write(piece)
                    if outbox.size >= block:
                        yield outbox.take()
        archive.close()
        yield outbox.take()
    finally:
        archive.fp = None  # after an error there must be no table of contents


def _check(name: str, names: set[str]) -> None:
    parts = PurePosixPath(name).parts
    bad = not parts or name[0] == "/" or name[-1] == "/" or ".." in parts or ":" in parts[0]
    if bad or "\\" in name:
        raise ValueError(f"not a usable name in an archive: {name!r}")
    if name in names:
        raise ValueError(f"two members have the name {name!r}")
    names.add(name)


def _read(path: Path, block: int) -> Generator[bytes, None, None]:
    """The content of a file, provided that it stays the same meanwhile."""
    with open(path, "rb") as file:
        before = os.fstat(file.fileno())
        size = 0
        while piece := file.read(block):
            size += len(piece)
            yield piece
        after = os.fstat(file.fileno())
    if size != before.st_size or (after.st_size, after.st_mtime_ns) != (size, before.st_mtime_ns):
        raise SourceChanged(f"{path} changed while it was read")
