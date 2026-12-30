"""Keep results of expensive work on disk, so that a job that starts again does not start over.

An entry is found by a digest of everything the result depends on, so a changed input or setting
simply has another name. An entry carries a checksum: a file that was cut off by a crash or changed
by somebody is a miss, never a wrong result.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import stat
import tempfile
import time
from collections.abc import Callable, Mapping
from pathlib import Path

_MAGIC = b"content-store-1\n"
_HEADER = len(_MAGIC) + hashlib.sha256().digest_size
_NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
_KEY = re.compile(r"[0-9a-f]{64}")
_ENTRY, _TEMPORARY = ".entry", ".part"


class ContentStore:
    """Byte strings under ``root/namespace``, at most ``max_age`` seconds old.

    Each namespace is a folder with a budget of its own, so one kind of result cannot push out
    another. ``version`` names the code that makes the results: change it when the code changes.

    The store is a cache and behaves like one. An unreadable, truncated or changed file is a miss,
    and a write that fails returns ``False``; neither raises :class:`OSError`. Any number of threads
    and processes may use one folder: a file is written under a name of its own and then renamed,
    so readers see a whole entry or none. Symbolic links are not followed, neither for the
    namespace's folder nor for entries. ``clock`` must agree with the time stamps of files.
    """

    def __init__(
        self,
        root: str | os.PathLike[str],
        namespace: str,
        *,
        version: str,
        max_bytes: int,
        max_age: float = 30 * 86_400,
        orphan_age: float = 3_600,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if not _NAME.fullmatch(namespace):
            raise ValueError("namespace: 1 to 64 of a-z, 0-9, _ and -, not starting with _ or -")
        if max_bytes < 1 or not max_age > 0 or not orphan_age > 0:
            raise ValueError("max_bytes, max_age and orphan_age must be above 0")
        self._folder = Path(root) / namespace
        self._version = version
        self._max_bytes = max_bytes
        self._max_age = max_age
        self._orphan_age = orphan_age
        self._clock = clock
        self._unchecked = 0  # bytes written by this object since it last looked at the budget

    def key(self, content: bytes | bytearray | memoryview, settings: Mapping[str, object]) -> str:
        """The name of the result made from ``content`` with ``settings``.

        Pass **every** setting that can change the result. They must be JSON values; another type
        raises :class:`TypeError`.
        """
        described = json.dumps([self._version, settings], sort_keys=True).encode()
        digest = hashlib.sha256(b"%d:" % len(described) + described)
        digest.update(content)
        return digest.hexdigest()

    def get(self, key: str) -> bytes | None:
        """The stored result, or ``None``."""
        path = self._path(key)
        try:
            if not self._is_plain_folder() or not _is_plain_file(os.lstat(path)):
                return None
            flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
            with open(os.open(path, flags), "rb") as file:
                facts = os.fstat(file.fileno())
                if (
                    not stat.S_ISREG(facts.st_mode)
                    or facts.st_size > self._max_bytes
                    or self._clock() - facts.st_mtime >= self._max_age
                ):
                    return None
                header, data = file.read(_HEADER), file.read()
        except OSError:
            return None
        return data if header == _MAGIC + hashlib.sha256(data).digest() else None

    def put(self, key: str, data: bytes) -> bool:
        """Store ``data``. ``False`` if it is larger than the budget or could not be written."""
        path = self._path(key)
        size = _HEADER + len(data)
        if size > self._max_bytes:
            return False
        temporary = None
        try:
            self._folder.mkdir(parents=True, exist_ok=True)
            if not self._is_plain_folder():
                return False
            handle, temporary = tempfile.mkstemp(suffix=_TEMPORARY, dir=self._folder)
            with open(handle, "wb") as file:
                # No fsync: after a power failure the checksum tells a damaged file.
                file.write(_MAGIC + hashlib.sha256(data).digest())
                file.write(data)
            os.replace(temporary, path)
        except OSError:
            if temporary is not None:
                with contextlib.suppress(OSError):
                    os.unlink(temporary)
            return False
        self._unchecked += size
        if self._unchecked >= self._max_bytes // 8:
            self._prune(path.name)
        return True

    def get_or_compute(
        self,
        content: bytes | bytearray | memoryview,
        settings: Mapping[str, object],
        compute: Callable[[], bytes],
    ) -> bytes:
        """The stored result of ``content`` and ``settings``, or a new one, which is stored."""
        key = self.key(content, settings)
        found = self.get(key)
        if found is not None:
            return found
        data = compute()
        self.put(key, data)
        return data

    def prune(self) -> int:
        """Delete what is too old, then the oldest entries until the budget is met.

        Also deletes unfinished files that a crashed writer left behind more than ``orphan_age``
        seconds ago. Returns the number of deleted files. ``put`` calls this each time an eighth of
        the budget has been written, so a namespace can be above its budget by that much for each
        writer.
        """
        return self._prune()

    def _prune(self, newest: str | None = None) -> int:
        """``newest`` goes last: file times are coarse, so others may seem to be just as new."""
        self._unchecked = 0
        now, removed = self._clock(), 0
        kept: list[tuple[bool, float, int, str]] = []
        try:
            if not self._is_plain_folder():
                return 0
            with os.scandir(self._folder) as files:
                for file in files:
                    if not file.name.endswith((_ENTRY, _TEMPORARY)):
                        continue
                    try:
                        facts = file.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    finished = file.name.endswith(_ENTRY)
                    limit = self._max_age if finished else self._orphan_age
                    if now - facts.st_mtime >= limit:
                        removed += _delete(file.path)
                    elif finished:
                        kept.append((file.name == newest, facts.st_mtime, facts.st_size, file.path))
        except OSError:
            return removed
        total = sum(size for _, _, size, _ in kept)
        for _, _, size, path in sorted(kept):
            if total <= self._max_bytes:
                break
            if _delete(path):
                total -= size
                removed += 1
        return removed

    def _path(self, key: str) -> Path:
        if not _KEY.fullmatch(key):
            raise ValueError("a key is made by key()")  # and is therefore never a path
        return self._folder / (key + _ENTRY)

    def _is_plain_folder(self) -> bool:
        facts = os.lstat(self._folder)
        return stat.S_ISDIR(facts.st_mode) and not _is_link(facts)


def _is_link(facts: os.stat_result) -> bool:
    """A symbolic link or, on Windows, a junction."""
    return stat.S_ISLNK(facts.st_mode) or (
        getattr(facts, "st_reparse_tag", 0) == getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", -1)
    )


def _is_plain_file(facts: os.stat_result) -> bool:
    return stat.S_ISREG(facts.st_mode) and not _is_link(facts)


def _delete(path: str) -> bool:
    try:
        os.unlink(path)
    except OSError:  # deleted by somebody else, or open on Windows; the next round will do
        return False
    return True
