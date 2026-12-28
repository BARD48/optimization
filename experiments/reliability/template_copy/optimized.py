"""Initialise once, and give every job a private copy of the result.

A tool that builds its profile, cache or database at its first run does so again for every job that
runs in isolation. Here that first run happens once per version, into a template. The template is
checked before it is used and never handed out itself.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import secrets
import shutil
import sys
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from types import TracebackType
from typing import IO

if sys.platform == "win32":
    import msvcrt

    def _lock_now(file: IO[bytes]) -> None:
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)

else:
    import fcntl

    def _lock_now(file: IO[bytes]) -> None:
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _locked(file: IO[bytes]) -> bool:
    """Take the lock if it is free. The system gives it back when the process ends, in any way."""
    try:
        _lock_now(file)
    except OSError:
        return False
    return True


#: Path inside the template -> size and time of a file, or ``None`` for a folder.
_Listing = dict[str, tuple[int, int] | None]


def _listing(folder: Path) -> _Listing:
    found: _Listing = {}
    for place, folders, files in os.walk(folder):
        for name in (*folders, *files):
            path = Path(place, name)
            if path.is_symlink():
                raise ValueError(f"a template must not contain links: {path.name}")
            info = path.stat()
            found[path.relative_to(folder).as_posix()] = (
                None if path.is_dir() else (info.st_size, info.st_mtime_ns)
            )
    return found


def _digests(folder: Path) -> dict[str, str | None]:
    return {
        name: None if facts is None else hashlib.sha256((folder / name).read_bytes()).hexdigest()
        for name, facts in sorted(_listing(folder).items())
    }


class TemplateStore:
    """Private copies of a folder that ``build(folder)`` fills, made anew for every ``version``.

    ``root`` can be shared by any number of processes on one machine. The template is read in full
    and compared with its digests when a store first uses it. Afterwards its names, sizes and times
    are compared before every copy. If something does not match, it is built again.

    Copies of processes that were killed are removed when the next store is opened. Templates of
    other versions are left alone, because another process may still need them.

    Threads can share one store. Use it in a ``with`` block or call :meth:`close`.
    """

    def __init__(
        self, root: str | os.PathLike[str], build: Callable[[Path], object], *, version: str
    ) -> None:
        key = hashlib.sha256(version.encode()).hexdigest()[:20]
        self.template = Path(root, "templates", key)
        self.builds = 0
        self._build_into = build
        self._seen: _Listing | None = None
        self._lock = threading.Lock()
        self._jobs = Path(root, "jobs")
        self._jobs.mkdir(parents=True, exist_ok=True)
        self.template.parent.mkdir(exist_ok=True)
        self._sweep()
        self._mark, self._own = self._claim()

    @contextmanager
    def copy(self) -> Iterator[Path]:
        """A folder with the content of the template, for the length of the ``with`` block.

        It belongs to this block alone and is deleted at its end. What ``build`` raises is passed
        on, and nothing is kept of a template that was not finished.
        """
        with self._lock:
            self._make_ready()
        place = self._own / secrets.token_hex(8)
        try:
            shutil.copytree(self.template / "files", place)
            yield place
        finally:
            shutil.rmtree(place, ignore_errors=True)  # what is still open goes with the sweep

    def _make_ready(self) -> None:
        files = self.template / "files"
        if self._seen is not None:
            if _listing(files) == self._seen:
                return
        elif self._is_sound():
            self._seen = _listing(files)
            return
        self._rebuild()
        self._seen = _listing(files)

    def _is_sound(self) -> bool:
        try:
            wanted = json.loads((self.template / "digests.json").read_bytes())
            return bool(wanted == _digests(self.template / "files"))
        except (OSError, ValueError):
            return False

    def _rebuild(self) -> None:
        """Build in a private place and move the result in with one rename."""
        work = self._own / f"build-{secrets.token_hex(8)}"
        try:
            (work / "files").mkdir(parents=True)
            self._build_into(work / "files")
            self.builds += 1
            (work / "digests.json").write_text(json.dumps(_digests(work / "files")), "utf-8")
            try:
                os.rename(work, self.template)
            except OSError:
                if self._is_sound():
                    return  # another process was faster, and its template is as good
                if self.template.exists():
                    os.rename(self.template, self._own / f"damaged-{secrets.token_hex(8)}")
                os.rename(work, self.template)
        finally:
            shutil.rmtree(work, ignore_errors=True)

    def _claim(self) -> tuple[IO[bytes], Path]:
        """A folder for this store, and a locked file beside it that says that we are alive."""
        while True:
            own = self._jobs / secrets.token_hex(8)
            mark = open(own.with_suffix(".lock"), "xb")  # noqa: SIM115
            # A sweep can be quicker than our lock; then take another name.
            if _locked(mark) and own.with_suffix(".lock").exists():
                own.mkdir()
                return mark, own
            mark.close()

    def _sweep(self) -> None:
        """Delete the folders of stores whose process is gone."""
        for name in self._jobs.glob("*.lock"):
            with contextlib.suppress(OSError):
                with open(name, "r+b") as mark:
                    if not _locked(mark):
                        continue
                    self._remove(name.with_suffix(""), name)
                name.unlink(missing_ok=True)  # Windows refuses while the file is open

    @staticmethod
    def _remove(folder: Path, mark: Path) -> None:
        shutil.rmtree(folder, ignore_errors=True)
        if folder.exists():
            raise OSError("something in it is still in use")
        with contextlib.suppress(PermissionError):
            mark.unlink()

    def close(self) -> None:
        """Remove all copies of this store. Can be repeated; the template stays."""
        if self._mark.closed:
            return
        shutil.rmtree(self._own, ignore_errors=True)
        self._mark.close()
        if not self._own.exists():
            with contextlib.suppress(OSError):
                self._own.with_suffix(".lock").unlink()

    def __enter__(self) -> TemplateStore:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.close()
