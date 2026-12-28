"""Make a variant of a folder without copying the big files that it does not change.

A hard link is a second name for the same file: no bytes are copied, and either name may be deleted
without harm to the other. The price is a rule. A linked file must never be changed in place,
because the change would appear under both names. So the files that will be edited are copied, and
a linked one is changed by writing a new file and putting it in the old one's place.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import stat
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass


class CloneError(ValueError):
    """The folder cannot be cloned as asked. Nothing was made."""


@dataclass
class CloneReport:
    linked: int = 0
    linked_bytes: int = 0  #: shared with the source, not written
    copied: int = 0
    copied_bytes: int = 0  #: really written
    refused_links: int = 0  #: files among the copied ones that could not be linked


def clone_tree(
    source: str | os.PathLike[str], target: str | os.PathLike[str], *, edited: Iterable[str] = ()
) -> CloneReport:
    """Make ``target``, which must not exist, a clone of the folder ``source``.

    ``edited`` names what will be changed in the clone, relative to it and with ``/``: files, or
    folders with everything in them. These become real copies. **All other files are hard links**:
    change them only with :func:`replace_file` or a program that does the same, in the clone as in
    the source. Where a link is not possible (another volume, a file system without links, too
    many links), the file is copied.

    Symbolic links are made again as they are and not followed. The source must not change
    meanwhile. It is never written to.

    Raises :class:`CloneError` before anything is made if a name in ``edited`` does not exist, if
    ``target`` lies inside of ``source``, or if there is something that is neither file, folder nor
    symbolic link. Raises ``FileExistsError`` if ``target`` exists. After any other ``OSError`` the
    incomplete target is removed as far as the system allows.
    """
    source, target = os.path.abspath(source), os.path.abspath(target)
    if _lies_in(target, source):
        raise CloneError("the target lies inside of the source")
    folders, files, links = _survey(source)
    known = {*folders, *files, *links}
    chosen = {os.path.normpath(name) for name in edited}
    missing = sorted(name for name in chosen if name not in known)
    if missing:
        raise CloneError(f"not in the source: {', '.join(missing)}")

    report = CloneReport()
    os.mkdir(target)
    try:
        for folder in folders:
            if folder != os.curdir:
                os.mkdir(os.path.join(target, folder))
        for file in files:
            old, new = os.path.join(source, file), os.path.join(target, file)
            if not _is_chosen(file, chosen):
                try:
                    os.link(old, new)
                except OSError:  # whatever the reason: if it is a real problem, copying has it too
                    report.refused_links += 1
                else:
                    report.linked += 1
                    report.linked_bytes += os.stat(new).st_size
                    continue
            shutil.copy2(old, new)
            report.copied += 1
            report.copied_bytes += os.stat(new).st_size
        for link, is_folder in links.items():
            to = os.readlink(os.path.join(source, link))
            os.symlink(to, os.path.join(target, link), target_is_directory=is_folder)
        for folder in reversed(folders):  # inner ones first, as filling one changes its times
            shutil.copystat(os.path.join(source, folder), os.path.join(target, folder))
    except BaseException:
        shutil.rmtree(target, ignore_errors=True)
        raise
    return report


def replace_file(path: str | os.PathLike[str], data: bytes) -> None:
    """Give the file ``path`` new content without touching the one that other names share with it.

    The content goes to a new file in the same folder, which then takes the name in one step, so a
    reader sees the old content or the new one. The permissions are kept. After an error the old
    file is still there and nothing is left over. ``FileNotFoundError`` if there is no such file.
    """
    path = os.path.abspath(path)
    handle, temporary = tempfile.mkstemp(prefix=".new-", dir=os.path.dirname(path))
    try:
        with open(handle, "wb") as file:
            file.write(data)
        shutil.copymode(path, temporary)
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.chmod(temporary, stat.S_IWRITE)  # Windows does not delete a read-only file
            os.unlink(temporary)
        raise


def _lies_in(path: str, folder: str) -> bool:
    folder = os.path.realpath(folder)
    try:
        return os.path.commonpath([folder, os.path.realpath(path)]) == folder
    except ValueError:  # on another drive
        return False


def _is_chosen(file: str, chosen: set[str]) -> bool:
    """Whether the file or a folder above it is in ``chosen``."""
    while file and file not in chosen:
        file = os.path.dirname(file)
    return bool(file) or os.curdir in chosen


def _survey(source: str) -> tuple[list[str], list[str], dict[str, bool]]:
    """Folders (outer ones first), files, and symbolic links with whether they lead to a folder."""
    folders, files = [os.curdir], []
    links: dict[str, bool] = {}
    for folder in folders:  # grows while it is read
        with os.scandir(os.path.join(source, folder)) as entries:
            for entry in entries:
                name = os.path.normpath(os.path.join(folder, entry.name))
                if entry.is_symlink():
                    links[name] = entry.is_dir()
                elif entry.is_dir(follow_symlinks=False):
                    tag = getattr(entry.stat(follow_symlinks=False), "st_reparse_tag", 0)
                    if tag == getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", -1):
                        raise CloneError(f"{name} is a junction")
                    folders.append(name)
                elif entry.is_file(follow_symlinks=False):
                    files.append(name)
                else:
                    raise CloneError(f"{name} is neither a file nor a folder")
    return folders, files, links
