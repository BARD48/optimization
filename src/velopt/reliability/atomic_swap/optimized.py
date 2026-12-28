"""Build beside, check, then swap.

Whoever reads a file or folder that is being rebuilt in place sees half of it, and a rebuild that
fails has already destroyed the old version. Here the new version is built under a name of its own
in the same folder, and takes the place of the old one by renaming.
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import time
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path


class NotVerified(Exception):
    """``verify`` returned ``False`` for the new version; the old one is still in place."""


def build_and_swap(
    target: str | os.PathLike[str],
    build: Callable[[Path], object],
    verify: Callable[[Path], object] | None = None,
    *,
    orphan_age: float = 24 * 3600.0,
) -> None:
    """Let ``build(path)`` make a file or folder at ``path`` and put it in the place of ``target``.

    ``verify(path)`` may look at the result and refuse it by raising or returning ``False``. On any
    error the new version is deleted, the old one stays as it was, and the error is raised.

    A **file** is replaced in one step: readers see the old or the new one, whole. A **folder**
    takes two renames, and between them readers find nothing for a moment. If the process dies
    exactly there, :func:`recover_swap` finishes the swap; this function calls it first, too.

    What earlier builds left behind when they were killed is deleted once it is ``orphan_age``
    seconds old. Only names of the form ``.<target>.<32 hex digits>.new`` or ``.old`` are touched.

    Several processes can replace the same file, and the last one wins. For a folder, let only one
    build run at a time.
    """
    place = Path(os.path.realpath(target))  # a link stays a link; what it points to is replaced
    recover_swap(place)
    _delete_orphans(place, orphan_age)
    stem = f".{place.name}.{uuid.uuid4().hex}"
    new, old = place.with_name(f"{stem}.new"), place.with_name(f"{stem}.old")
    try:
        build(new)
        if not new.exists():
            raise FileNotFoundError(f"build made nothing at {new}")
        if place.exists() and place.is_dir() != new.is_dir():
            raise ValueError(f"{place} would change from a file to a folder or back")
        if verify is not None and verify(new) is False:
            raise NotVerified(f"the new version of {place} was refused")
        if place.exists():
            shutil.copymode(place, new)  # a file that only its owner may read must stay like that
        _flush(new)
        if place.is_dir():
            _move(place, old)
            try:
                _move(new, place)
            except OSError:  # somebody made this name meanwhile, or holds a file in it
                _move(old, place)
                raise
        else:
            _move(new, place)
        _flush_names(place.parent)
    except BaseException:
        # Stopped between the two renames? Then old and new are the pair that recover_swap needs.
        if place.exists() or not old.exists():
            _delete(new)
        raise
    _delete(old)


def recover_swap(target: str | os.PathLike[str]) -> bool:
    """Finish the swap of a folder that was interrupted between its two renames.

    Call it once before the first use of the folder, for example at the start of the service. The
    version that is moved in had been built and verified completely. Returns whether there was
    something to do.
    """
    place = Path(os.path.realpath(target))
    if place.exists():
        return False
    for old in _own(place, "old"):
        new = old.with_suffix(".new")
        if new.exists():
            _move(new, place)
            _flush_names(place.parent)
            _delete(old)
            return True
    return False


def _own(place: Path, kinds: str) -> Iterator[Path]:
    """Paths that this module made for ``place``, and no others."""
    pattern = re.compile(rf"\.{re.escape(place.name)}\.[0-9a-f]{{32}}\.({kinds})")
    if place.parent.is_dir():
        for path in sorted(place.parent.iterdir()):
            if pattern.fullmatch(path.name):
                yield path


def _delete_orphans(place: Path, age: float) -> None:
    limit = time.time() - age
    for path in _own(place, "new|old"):
        with contextlib.suppress(OSError):
            if path.stat().st_mtime <= limit:
                _delete(path)


def _delete(path: Path) -> None:
    """Delete what is there; what cannot be deleted now is an orphan for later."""
    if path.is_dir():
        shutil.rmtree(path, ignore_errors=True)
    else:
        with contextlib.suppress(OSError):
            path.unlink()


#: Waits between the attempts to rename, about a second altogether. Many short ones, because a
#: file that is read all the time is free only for moments.
_PAUSES = (0.001, 0.002, 0.003, 0.005, 0.008, *(0.013, 0.007, 0.011, 0.009, 0.010) * 20)


def _move(source: Path, destination: Path) -> None:
    """Rename. Windows refuses while anybody has the file open, so there it is tried for a while."""
    for pause in _PAUSES:
        try:
            os.replace(source, destination)
            return
        except PermissionError:
            if os.name != "nt":
                raise
        time.sleep(pause)
    os.replace(source, destination)


def _flush(path: Path) -> None:
    """Bring the content to the disk before the name points to it, in case the power fails."""
    if path.is_dir():
        for folder, _, files in os.walk(path):
            for name in files:
                _flush_file(Path(folder, name))
            _flush_names(Path(folder))
    else:
        _flush_file(path)


def _flush_file(path: Path) -> None:
    if path.is_symlink():
        return
    # Windows flushes only what is open for writing. A file that may not be opened is left out.
    with contextlib.suppress(PermissionError):
        handle = os.open(path, os.O_RDWR if os.name == "nt" else os.O_RDONLY)
        try:
            os.fsync(handle)
        finally:
            os.close(handle)


def _flush_names(folder: Path) -> None:
    """Bring renames in a folder to the disk, where the system can do that (Windows cannot)."""
    if os.name != "nt":
        handle = os.open(folder, os.O_RDONLY)
        try:
            with contextlib.suppress(OSError):  # some network file systems refuse
                os.fsync(handle)
        finally:
            os.close(handle)
