"""Unpack a ZIP file from outside without letting it fill the disk or leave its folder.

A small archive can hold gigabytes of zeros, millions of files, or names such as ``../../start``.
Its directory, at the end of the file, states the names and sizes of all members, so most of that
can be refused before anything is unpacked. The directory can lie, so every member is counted again
while it is read, and must have exactly the size it stated.
"""

from __future__ import annotations

import copy
import stat
import zipfile
import zlib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

_CHUNK = 64 * 1024
#: Bytes in front of every member's data, not counting its name.
_LOCAL_HEADER = 30
#: Names Windows gives to devices, with any ending; files of that name are refused everywhere.
_DEVICES = {"con", "prn", "aux", "nul", "conin$", "conout$"} | {
    f"{device}{number}" for device in ("com", "lpt") for number in "0123456789¹²³"
}


class ArchiveError(ValueError):
    """The archive is damaged, breaks a limit, has an unsafe name or lies about a size."""


@dataclass(frozen=True)
class ArchiveLimits:
    """What is accepted. A value equal to its limit is fine."""

    #: Members, folders included.
    max_files: int = 1_000
    #: Bytes of all members together, unpacked.
    max_total: int = 500_000_000
    #: Unpacked bytes for each packed byte, over the whole archive.
    max_ratio: float = 100.0

    def __post_init__(self) -> None:
        if self.max_files < 0 or self.max_total < 0 or not self.max_ratio > 0:
            raise ValueError("limits must not be negative, and max_ratio must be above 0")


@dataclass(frozen=True)
class ArchiveFacts:
    """What the directory states."""

    files: int
    total: int
    packed: int


def _check_name(member: zipfile.ZipInfo) -> None:
    """Accept only plain relative paths that mean the same on every system."""
    name = member.orig_filename  # as written; ``filename`` is already altered by the library
    parts = name.removesuffix("/").split("/")
    for part in parts:
        device = part.split(".")[0].rstrip(" ").lower()
        if (
            part in ("", ".", "..")
            or part[-1] in ". "
            or device in _DEVICES
            or any(sign in '\\:*?"<>|' or ord(sign) < 32 for sign in part)
        ):
            raise ArchiveError(f"unsafe name {name!r}")
    if stat.S_IFMT(member.external_attr >> 16) not in (0, stat.S_IFREG, stat.S_IFDIR):
        raise ArchiveError(f"{name!r} is a link or a special file")


def check_archive(
    archive: zipfile.ZipFile, limits: ArchiveLimits = ArchiveLimits()
) -> ArchiveFacts:
    """Judge an open archive by its directory alone; nothing is unpacked.

    Raises :class:`ArchiveError` for too many members, too many bytes, too high a ratio, names that
    are absolute, climb out of the folder, name a drive or a device or appear twice (also when they
    differ only in case), links, members that share their packed bytes, encrypted ones, and packing
    methods other than stored and deflated. The sizes are only what the archive says;
    :func:`extract_archive` enforces them.
    """
    members = archive.infolist()
    if len(members) > limits.max_files:
        raise ArchiveError(f"{len(members)} members, {limits.max_files} are allowed")
    seen: set[str] = set()
    for member in members:
        _check_name(member)
        key = member.orig_filename.removesuffix("/").casefold()
        if key in seen:
            raise ArchiveError(f"{member.orig_filename!r} appears twice")
        seen.add(key)
        if member.flag_bits & 1:
            raise ArchiveError(f"{member.orig_filename!r} is encrypted")
        if member.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            raise ArchiveError(f"{member.orig_filename!r} has an unsupported packing method")
    end = 0
    for member in sorted(members, key=lambda member: member.header_offset):
        if member.header_offset < end:
            raise ArchiveError(f"{member.orig_filename!r} overlaps another member")
        end = member.header_offset + _LOCAL_HEADER + member.compress_size
    total = sum(member.file_size for member in members)
    packed = sum(member.compress_size for member in members)
    if total > limits.max_total:
        raise ArchiveError(f"{total} bytes unpacked, {limits.max_total} are allowed")
    if total > limits.max_ratio * packed:
        raise ArchiveError(f"{packed} bytes would become {total}, more than {limits.max_ratio:g}:1")
    return ArchiveFacts(len(members), total, packed)


def _read(archive: zipfile.ZipFile, member: zipfile.ZipInfo) -> Iterator[bytes]:
    """The member in chunks. Ends with an error as soon as it is not what the directory said."""
    # The library stops at the stated size without a word. Told a larger one, it reads on to the
    # real end of the member, and the count below decides.
    member_to_its_end = copy.copy(member)
    member_to_its_end.file_size += _CHUNK
    count = 0
    with archive.open(member_to_its_end) as stream:
        while chunk := stream.read(min(_CHUNK, member.file_size + 1 - count)):
            count += len(chunk)
            if count > member.file_size:
                raise ArchiveError(f"{member.filename!r} is larger than it states")
            yield chunk
    if count != member.file_size:
        raise ArchiveError(f"{member.filename!r} is smaller than it states")


def extract_archive(
    source: str | Path | BinaryIO,
    folder: str | Path,
    limits: ArchiveLimits = ArchiveLimits(),
) -> list[Path]:
    """Unpack a ZIP file into ``folder`` and return the files, in the archive's order.

    The directory is checked first, see :func:`check_archive`; then each member is counted while it
    is written, so no more than ``limits.max_total`` bytes ever reach the disk. ``folder`` is made
    if needed; use an empty one that nobody else writes to. Files that exist are never overwritten:
    that raises ``FileExistsError``.

    On any error the files written by this call are removed again (folders may stay) and the error
    is raised; a damaged archive gives :class:`ArchiveError`.
    """
    folder, written = Path(folder), []
    try:
        with zipfile.ZipFile(source) as archive:
            check_archive(archive, limits)
            folder.mkdir(parents=True, exist_ok=True)
            for member in archive.infolist():
                target = folder.joinpath(*member.orig_filename.split("/"))
                if member.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    if member.file_size:
                        raise ArchiveError(f"folder {member.filename!r} has content")
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("xb") as file:
                    written.append(target)
                    for chunk in _read(archive, member):
                        file.write(chunk)
    except BaseException as error:
        for path in written:
            path.unlink(missing_ok=True)
        if isinstance(error, zipfile.BadZipFile | zlib.error | EOFError):
            raise ArchiveError(f"damaged archive: {error}") from error
        raise
    return written
