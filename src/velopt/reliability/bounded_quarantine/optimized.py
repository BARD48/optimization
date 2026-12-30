"""Keep failed outputs for a later look, but never more than fits.

An output that failed a check is evidence. Deleted, nobody finds out what was wrong with it. Kept
without a limit, it fills the disk one day. Here it moves to a folder with a limit on the number of
files, their bytes and their age, and the oldest ones make room for the new.
"""

from __future__ import annotations

import contextlib
import errno
import os
import re
import secrets
import shutil
import stat
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

#: Time of arrival in nanoseconds, a random part, the original name. Sorts by arrival.
_KEPT = re.compile(r"(\d{20})-[0-9a-f]{8}-.")
_PARTIAL = "partial-"
#: File times and the clock may disagree by this much without meaning anything.
_CLOCK_STEP = 1.0


@dataclass(frozen=True, order=True)
class _Entry:
    finished: bool  # sorts leftovers of a broken copy in front
    arrived: float
    path: str
    size: int
    in_progress: bool


class Quarantine:
    """A folder for failed files with at most ``max_files`` files and ``max_bytes`` bytes.

    Nothing older than ``max_age`` seconds is kept. The folder must belong to the quarantine
    alone, because whatever else lies in it is counted and in the end deleted as well. Room is
    made before a file is moved in, so the limits also hold if the process dies at any point.

    A file that was changed within the last ``settle`` seconds, other than by its arrival, is
    treated as being written: it counts, but is not deleted. Only regular files are kept and only
    names in the folder itself are deleted. No link is followed.

    Threads can share one object. Several processes can share one folder; if they add files at the
    same moment, the limits can be exceeded by those files until the next call. ``clock`` is the
    wall clock, like the times of files.
    """

    def __init__(
        self,
        folder: str | os.PathLike[str],
        *,
        max_files: int = 100,
        max_bytes: int = 100 * 1024 * 1024,
        max_age: float = 7 * 86_400.0,
        settle: float = 60.0,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if max_files < 1 or max_bytes < 1 or max_age <= 0 or settle < 0:
            raise ValueError("the limits must be positive and settle not negative")
        self.folder = Path(folder)
        self.max_files = max_files
        self.max_bytes = max_bytes
        self.max_age = max_age
        self.settle = settle
        self._clock = clock
        self._last = 0
        self._lock = threading.Lock()
        self.folder.mkdir(parents=True, exist_ok=True)
        self.prune()

    def keep(self, file: str | os.PathLike[str]) -> Path | None:
        """Move ``file`` into the quarantine and return its new path.

        ``None`` means that it does not fit: it alone is larger than ``max_bytes``, or files that
        are being written, or on Windows are open anywhere, take up the room. It was not touched
        then, so you may try again a little later; what becomes of it is up to you. Raises
        ``ValueError`` if it is a folder, a link or a device, and ``OSError`` if it cannot be read
        or moved.
        """
        source = Path(file)
        info = os.lstat(source)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError(f"{source} is not a regular file")
        if info.st_size > self.max_bytes:
            return None
        with self._lock:
            _, room = self._make_room(1, info.st_size)
            if not room:
                return None
            target = self.folder / self._new_name(source.name)
            try:
                os.rename(source, target)
            except OSError as error:
                if error.errno != errno.EXDEV:
                    raise
                self._bring_over(source, target, info)
        return target

    def prune(self) -> int:
        """Delete what is above the limits, oldest first; returns the number of files deleted."""
        with self._lock:
            return self._make_room(0, 0)[0]

    def kept(self) -> list[Path]:
        """The files that can be inspected, oldest first."""
        return [Path(entry.path) for entry in sorted(self._entries()) if entry.finished]

    def _make_room(self, files: int, size: int) -> tuple[int, bool]:
        """Delete until ``files`` more files with ``size`` bytes fit; how many, and whether so."""
        entries, now, deleted = sorted(self._entries()), self._clock(), 0
        files += len(entries)
        size += sum(entry.size for entry in entries)
        for entry in entries:
            if entry.in_progress:
                continue
            if (
                entry.finished
                and now - entry.arrived <= self.max_age
                and files <= self.max_files
                and size <= self.max_bytes
            ):
                break  # and all that follow are younger
            try:
                os.unlink(entry.path)  # of a link, this is the link itself
            except FileNotFoundError:
                deleted -= 1  # another process was faster
            except OSError:
                continue  # somebody has it open; it goes next time
            deleted += 1
            files -= 1
            size -= entry.size
        return deleted, files <= self.max_files and size <= self.max_bytes

    def _entries(self) -> Iterator[_Entry]:
        now = self._clock()
        with os.scandir(self.folder) as found:
            for item in found:
                name = _KEPT.match(item.name)
                try:
                    # Windows gives the first one away with the listing. It can lag behind for a
                    # file that is still open, but there such a file cannot be deleted anyway.
                    info = item.stat(follow_symlinks=False) if name else os.lstat(item.path)
                except FileNotFoundError:
                    continue
                if stat.S_ISDIR(info.st_mode):
                    continue
                arrived = int(name[1]) / 1e9 if name else min(info.st_mtime, now)
                # A kept file is complete when it arrives. Only a change after that is a sign
                # that somebody still has it open.
                touched = name is None or info.st_mtime > arrived + _CLOCK_STEP
                yield _Entry(
                    finished=not item.name.startswith(_PARTIAL),
                    arrived=arrived,
                    path=item.path,
                    size=info.st_size,
                    in_progress=touched and abs(now - info.st_mtime) < self.settle,
                )

    def _new_name(self, name: str) -> str:
        while len(os.fsencode(name)) > 150:  # file systems allow 255 bytes; keep the ending
            name = name[1:]
        self._last = max(self._last + 1, int(self._clock() * 1e9))
        return f"{self._last:020d}-{secrets.token_hex(4)}-{name}"

    def _bring_over(self, source: Path, target: Path, info: os.stat_result) -> None:
        """Move from another file system: a copy under a second name, then one rename."""
        partial = target.with_name(_PARTIAL + target.name)
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
        try:
            with (
                open(source, "rb", opener=lambda path, _: os.open(path, flags)) as old,
                open(partial, "xb") as new,
            ):
                shutil.copyfileobj(old, new)
                new.flush()
                os.fsync(new.fileno())
            os.replace(partial, target)
        except BaseException:
            with contextlib.suppress(OSError):
                partial.unlink()
            raise
        os.utime(target, ns=(info.st_atime_ns, info.st_mtime_ns))
        source.unlink()
