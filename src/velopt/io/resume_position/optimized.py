"""Read a growing file from where the last run stopped, also after a restart and a rotation.

A reader that starts at the beginning sends everything again; one that starts at the end skips
what was written while it was away. Remembering a position is the answer, if it is saved after
the delivery, together with something that tells whether the file is still the same one.
"""

from __future__ import annotations

import glob
import hashlib
import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import BinaryIO

_MARK = 256


class LineTooLong(ValueError):
    """A line does not fit into ``max_bytes``, so the reader cannot get past it."""


@dataclass(frozen=True)
class _Place:
    """A position, and what the file looked like there: its identity and the bytes before it."""

    device: int
    inode: int
    position: int
    mark: str

    @classmethod
    def of(cls, file: BinaryIO, position: int) -> _Place:
        facts = os.fstat(file.fileno())
        file.seek(max(0, position - _MARK))
        mark = hashlib.sha256(file.read(min(position, _MARK))).hexdigest()
        return cls(facts.st_dev, facts.st_ino, position, mark)

    def is_in(self, file: BinaryIO) -> bool:
        return (
            os.fstat(file.fileno()).st_size >= self.position
            and _Place.of(file, self.position) == self
        )


def _open(path: Path, tolerated: type[OSError]) -> BinaryIO | None:
    """The open file, which the caller closes, or ``None`` after a tolerated error."""
    try:
        return open(path, "rb")
    except tolerated:
        return None


class PositionedReader:
    """Delivers each complete line of a file at least once, across restarts.

    :meth:`read` returns the next lines, :meth:`commit` saves that they are dealt with. Commit
    after the delivery: a crash in between sends that batch again, and never loses it. Without a
    commit, ``read`` returns the same lines once more.

    A renamed file is recognised and read to its end before the new one is started, if it is still
    in the same folder under a name that begins with the old one (``app.log.1``). If it is gone,
    or the file was cut short in place, reading starts at the beginning and ``gap`` is true: lines
    may be missing. One reader per ``state`` file; not safe for threads.
    """

    def __init__(
        self,
        path: str | os.PathLike[str],
        state: str | os.PathLike[str],
        *,
        max_bytes: int = 1 << 20,
    ) -> None:
        if max_bytes < 1:
            raise ValueError("max_bytes must be at least 1")
        self._path, self._state, self._max_bytes = Path(path), Path(state), max_bytes
        self._saved = self._load()
        self._pending: _Place | None = None
        self.gap = False

    def read(self) -> list[bytes]:
        """The next complete lines, up to ``max_bytes``, without their ``\\n``. May be empty.

        A last line without a line end is left for later. Raises :class:`LineTooLong`.
        """
        self._pending, self.gap = None, False
        current = _open(self._path, FileNotFoundError)  # not written yet, or just renamed
        try:
            if self._saved is None:
                return self._take(current, 0) if current else []
            if current and self._saved.is_in(current):
                return self._take(current, self._saved.position)
            old = self._moved(self._saved)
            if old:
                with old:
                    # Once the new file has content, nobody will finish the old one's last line.
                    over = current is not None and os.fstat(current.fileno()).st_size > 0
                    lines = self._take(old, self._saved.position, last=over)
                if lines:
                    return lines
            self.gap = old is None
            return self._take(current, 0) if current else []
        finally:
            if current:
                current.close()

    def commit(self) -> None:
        """Save that the lines of the last :meth:`read` need not be delivered again."""
        if self._pending is None:
            return
        new = self._state.with_name(f"{self._state.name}.new")
        with open(new, "w", encoding="utf-8") as file:
            json.dump(asdict(self._pending), file)
            file.flush()
            os.fsync(file.fileno())
        os.replace(new, self._state)
        self._saved, self._pending = self._pending, None

    def _load(self) -> _Place | None:
        try:
            text = self._state.read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        try:
            return _Place(**json.loads(text))
        except (ValueError, TypeError) as error:
            raise ValueError(f"{self._state} holds no position: {error}") from error

    def _moved(self, place: _Place) -> BinaryIO | None:
        for other in sorted(self._path.parent.glob(f"{glob.escape(self._path.name)}?*")):
            file = _open(other, OSError)  # may be a folder, or gone since it was listed
            if file and place.is_in(file):
                return file
            if file:
                file.close()
        return None

    def _take(self, file: BinaryIO, start: int, *, last: bool = False) -> list[bytes]:
        file.seek(start)
        data = file.read(self._max_bytes)
        full = len(data) == self._max_bytes
        end = len(data) if last and not full else data.rfind(b"\n") + 1
        if not end:
            if full:
                raise LineTooLong(
                    f"{self._path}: a line at {start} exceeds {self._max_bytes} bytes"
                )
            return []
        self._pending = _Place.of(file, start + end)
        return data[:end].removesuffix(b"\n").split(b"\n")
