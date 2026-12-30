"""Give every arm of a comparison the same data to start from, and prove it.

The first arm fills a table, warms a cache, teaches the statistics; the second arm inherits all of
it. Run the arms in the other order and the other one wins. Here a snapshot of the data is taken
once and put back before each arm, caches are cleared by the functions you name, and a digest of
the restored data must equal the snapshot's. At the end, also after an error, the original is back.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path

#: Files that SQLite keeps next to a database. "-shm" is rebuilt, so it is removed, never kept.
_KEPT_BESIDE = ("-wal", "-journal")
_DROPPED_BESIDE = ("-shm",)


class StateDiffers(RuntimeError):
    """The data is not what the snapshot holds, although it was just put back."""


def _beside(path: Path, endings: Iterable[str]) -> list[Path]:
    return [path.with_name(path.name + ending) for ending in endings]


def _entries(path: Path) -> list[tuple[str, Path]]:
    if path.is_dir():
        return [(item.relative_to(path).as_posix(), item) for item in path.rglob("*")]
    beside = [item for item in _beside(path, _KEPT_BESIDE) if item.exists()]
    return [("", path), *((item.name[len(path.name) :], item) for item in beside)]


def state_digest(path: str | os.PathLike[str]) -> str:
    """A digest of names and contents of a folder, or of a file and its SQLite companions.

    It does not depend on the order in which the system lists files, nor on times or rights.
    """
    total = hashlib.sha256()
    for name, item in sorted(_entries(Path(path))):
        if item.is_symlink():
            kind, content = b"link", os.readlink(item).encode()
        elif item.is_dir():
            kind, content = b"folder", b""
        else:
            with open(item, "rb") as file:
                kind, content = b"file", hashlib.file_digest(file, "sha256").digest()
        for part in (kind, name.encode("utf-8", "surrogateescape"), content):
            total.update(len(part).to_bytes(8, "big") + part)
    return total.hexdigest()


def _copy(source: Path, target: Path) -> None:
    """Make ``target`` equal to ``source``: a folder's content, or a file with its companions."""
    if source.is_dir():
        for item in target.iterdir() if target.is_dir() else ():
            if item.is_dir() and not item.is_symlink():
                shutil.rmtree(item)
            else:
                item.unlink()
        shutil.copytree(source, target, symlinks=True, dirs_exist_ok=True)
        return
    for item in _beside(target, (*_KEPT_BESIDE, *_DROPPED_BESIDE)):
        item.unlink(missing_ok=True)
    pairs = zip(_beside(source, _KEPT_BESIDE), _beside(target, _KEPT_BESIDE), strict=True)
    for old, new in [(source, target), *pairs]:
        if old.exists():
            shutil.copy2(old, new)


class ArmState:
    """The snapshot of one comparison. Call :meth:`restore` before each arm."""

    def __init__(self, path: Path, snapshot: Path, resets: tuple[Callable[[], object], ...]):
        self.path, self.snapshot = path, snapshot
        self.digest = state_digest(snapshot)
        self.restored = 0
        self._resets = resets

    def restore(self) -> str:
        """Put the snapshot back, clear the caches, and return the digest of the data now.

        Raises :class:`StateDiffers` if the data does not match, for example because a program
        still writes to it. The arm must not run then.
        """
        _copy(self.snapshot, self.path)
        for reset in self._resets:
            reset()
        now = state_digest(self.path)
        if now != self.digest:
            raise StateDiffers(f"{self.path} changed while it was being restored")
        self.restored += 1
        return now


@contextmanager
def fresh_state(
    path: str | os.PathLike[str], *, resets: Iterable[Callable[[], object]] = ()
) -> Iterator[ArmState]:
    """``with fresh_state(folder) as state:``, and ``state.restore()`` before each arm.

    ``path`` is a folder or a single file, such as an SQLite database. Nothing may have it open
    while it is copied or restored. ``resets`` are called after every restore, also the last one:
    clear there what the programs remember about the data.

    When the block ends, normally or not, the original data is put back. If that fails, the error
    says where the snapshot is, and the snapshot is kept. Not for two threads at a time.
    """
    target = Path(path).resolve(strict=True)
    holder = Path(tempfile.mkdtemp(prefix="arm-state-"))
    snapshot = holder / "snapshot"
    try:
        before = state_digest(target)
        _copy(target, snapshot)
        state = ArmState(target, snapshot, tuple(resets))
        if state.digest != before:
            raise StateDiffers(f"{target} changed while the snapshot was taken")
    except BaseException:
        shutil.rmtree(holder, ignore_errors=True)
        raise
    try:
        yield state
    finally:
        try:
            state.restore()
        except BaseException as error:
            error.add_note(f"the original data is kept in {snapshot}")
            raise
        shutil.rmtree(holder, ignore_errors=True)
