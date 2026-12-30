"""Pack what matters of a tree into one stream; unpack it next to the one who works on it.

A tool that opens thousands of small files through a remote or virtual file system pays a round
trip for every open and stat. The side that has the files can walk them cheaply. It sends one
sequential stream, and the other side unpacks it into a temporary folder of its own.

The stream is a tar archive whose last member states how much it holds, so that a stream cut
short between two files is not taken for a whole tree.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import stat
import tarfile
import tempfile
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path

#: A pattern matches one name. With a slash at its end it matches folders only.
DEFAULT_EXCLUDE: tuple[str, ...] = (
    ".git/",
    ".hg/",
    ".svn/",
    "node_modules/",
    ".venv/",
    "venv/",
    "__pycache__/",
    ".mypy_cache/",
    ".pytest_cache/",
    ".ruff_cache/",
    "target/",
    "build/",
    "dist/",
    "*.pyc",
)
_END = ".staged-tree-end"
_DEVICES = {"con", "prn", "aux", "nul", "conin$", "conout$"} | {
    f"{device}{number}" for device in ("com", "lpt") for number in "0123456789¹²³"
}


class StageError(ValueError):
    """The tree cannot be packed, or the stream is cut, damaged, unsafe or over a limit."""


@dataclass(frozen=True)
class LeftOut:
    files: int
    bytes: int


@dataclass(frozen=True)
class StagedTree:
    """Where to work, and what that copy is.

    ``files``, ``bytes`` and ``left_out`` describe what came over; for a tree used in place they
    are ``None``, ``None`` and empty. ``revision`` is the text the giver of the files passed.
    """

    root: Path
    staged: bool
    revision: str
    files: int | None
    bytes: int | None
    left_out: Mapping[str, LeftOut]


def _unsafe(name: str) -> bool:
    """Whether a relative name with ``/`` could mean something else on some system."""
    try:
        name.encode("utf-8")
    except UnicodeEncodeError:
        return True
    if any(sign in '\\:<>"|?*' or ord(sign) < 32 for sign in name):
        return True
    return any(
        part in ("", ".", "..")
        or part[-1] in ". "
        or part.split(".")[0].rstrip().lower() in _DEVICES
        for part in name.split("/")
    )


def _matching(name: str, is_folder: bool, patterns: Sequence[str]) -> str | None:
    for pattern in patterns:
        folders_only = pattern.endswith("/")
        if (is_folder or not folders_only) and fnmatchcase(name, pattern.removesuffix("/")):
            return pattern
    return None


def _is_redirect(path: str) -> bool:
    """A symbolic link or, on Windows, a junction, below a folder that is itself neither."""
    return os.path.normcase(os.path.realpath(path)) != os.path.normcase(path)


def _weigh(path: str) -> tuple[int, int]:
    """Files and bytes below an excluded folder. Links are counted and not followed."""
    files = size = 0
    pending = [path]
    while pending:
        with os.scandir(pending.pop()) as entries:
            for entry in entries:
                if entry.is_dir(follow_symlinks=False) and not _is_redirect(entry.path):
                    pending.append(entry.path)
                else:
                    files += 1
                    if entry.is_file(follow_symlinks=False):
                        size += entry.stat(follow_symlinks=False).st_size
    return files, size


def _header(name: str, size: int, mode: int, mtime: int, kind: bytes = tarfile.REGTYPE) -> bytes:
    info = tarfile.TarInfo(name)
    info.size, info.mode, info.mtime, info.type = size, mode, mtime, kind
    return info.tobuf(tarfile.PAX_FORMAT, "utf-8", "strict")


def _padding(size: int) -> bytes:
    return bytes(-size % tarfile.BLOCKSIZE)


def pack_tree(
    root: str | os.PathLike[str],
    *,
    exclude: Sequence[str] = DEFAULT_EXCLUDE,
    max_file_bytes: int | None = None,
    revision: str = "",
    chunk_size: int = 1 << 16,
) -> Iterator[bytes]:
    """The tree below ``root`` as byte chunks of about ``chunk_size``.

    Left out, and counted in the stream under the rule that did it: what matches ``exclude``,
    files above ``max_file_bytes``, ``"link"`` (links to folders or out of the tree; a link to a
    file inside is sent as that file), ``"special"`` (pipes, sockets, devices) and
    ``"unportable name"``. ``revision`` is recorded as given; the stream does not check it.

    ``OSError`` for what cannot be read, ``StageError`` for a file that changes while it is
    read. The receiver sees either as a cut stream. Blocks while it reads.
    """
    if chunk_size < 1:
        raise ValueError("chunk_size must be at least 1")
    top = os.path.realpath(root)
    if not os.path.isdir(top):
        raise NotADirectoryError(f"not a folder: {os.fspath(root)}")
    buffer = bytearray()
    left_out: dict[str, list[int]] = {}
    files = total = 0

    def leave(rule: str, count: int, size: int) -> None:
        entry = left_out.setdefault(rule, [0, 0])
        entry[0] += count
        entry[1] += size

    pending = [(top, "")]
    while pending:
        folder, prefix = pending.pop()
        with os.scandir(folder) as scan:
            entries = sorted(scan, key=lambda entry: entry.name)
        for entry in entries:
            if len(buffer) >= chunk_size:
                yield bytes(buffer)
                buffer.clear()
            name = prefix + entry.name
            redirect = entry.is_symlink() or (
                entry.is_dir(follow_symlinks=False) and _is_redirect(entry.path)
            )
            is_folder = not redirect and entry.is_dir(follow_symlinks=False)
            rule = _matching(entry.name, is_folder, exclude)
            if rule is None and (_unsafe(name) or name == _END):
                rule = "unportable name"
            if is_folder:
                if rule is not None:
                    leave(rule, *_weigh(entry.path))
                    continue
                buffer += _header(name, 0, 0o755, 0, tarfile.DIRTYPE)
                pending.append((entry.path, name + "/"))
                continue
            source = entry.path
            if redirect and rule is None:
                source = os.path.realpath(entry.path)
                inside = source.startswith(os.path.join(top, ""))
                if not (inside and os.path.isfile(source)):
                    rule = "link"
            if rule is None and not stat.S_ISREG(os.stat(source).st_mode):
                rule = "special"
            if (
                rule is None
                and max_file_bytes is not None
                and os.stat(source).st_size > max_file_bytes
            ):
                rule = "too large"
            if rule is not None:
                size = 0 if redirect else entry.stat(follow_symlinks=False).st_size
                leave(rule, 1, size)
                continue
            with open(source, "rb") as file:
                state = os.fstat(file.fileno())
                mode = 0o755 if state.st_mode & stat.S_IXUSR else 0o644
                buffer += _header(name, state.st_size, mode, int(state.st_mtime))
                remaining = state.st_size
                while remaining:
                    piece = file.read(min(remaining, chunk_size))
                    if not piece:
                        raise StageError(f"{name} became shorter while it was read")
                    remaining -= len(piece)
                    buffer += piece
                    if len(buffer) >= chunk_size:
                        yield bytes(buffer)
                        buffer.clear()
                if file.read(1):
                    raise StageError(f"{name} grew while it was read")
            buffer += _padding(state.st_size)
            files += 1
            total += state.st_size
    facts = {"revision": revision, "files": files, "bytes": total, "left_out": left_out}
    end = json.dumps(facts).encode("ascii")
    buffer += _header(_END, len(end), 0o644, 0) + end + _padding(len(end))
    buffer += bytes(2 * tarfile.BLOCKSIZE)
    yield bytes(buffer)


class _ChunkReader(io.RawIOBase):
    """A file over byte chunks that refuses to read more than ``limit`` bytes of them."""

    def __init__(self, chunks: Iterator[bytes], limit: int) -> None:
        super().__init__()
        self._chunks = chunks
        self._rest = memoryview(b"")
        self._left = limit
        self.failure: Exception | None = None  # what the iterator itself raised

    def readable(self) -> bool:
        return True

    def read(self, size: int = -1, /) -> bytes:
        while not self._rest:
            try:
                chunk = next(self._chunks, None)
            except Exception as error:
                self.failure = error
                raise
            if chunk is None:
                return b""
            self._left -= len(chunk)
            if self._left < 0:
                raise StageError("the stream is larger than the limits allow")
            self._rest = memoryview(chunk)
        end = len(self._rest) if size < 0 else size
        piece, self._rest = bytes(self._rest[:end]), self._rest[end:]
        return piece


def _unpack(
    reader: _ChunkReader, root: Path, max_bytes: int, max_files: int
) -> tuple[int, int, str, dict[str, LeftOut]]:
    members = files = total = 0
    with tarfile.open(fileobj=reader, mode="r|", encoding="utf-8") as archive:
        while (member := archive.next()) is not None:
            name = member.name
            if _unsafe(name):
                raise StageError(f"unsafe name in the stream: {name!r}")
            if not (member.isreg() or member.isdir()) or member.issparse():
                raise StageError(f"{name!r} is not a plain file or folder")
            content = archive.extractfile(member) if member.isreg() else None
            if name == _END and content is not None:
                if member.size > max_bytes + (1 << 16):
                    raise StageError("the end record is too large")
                facts = json.loads(content.read())
                if (facts["files"], facts["bytes"]) != (files, total):
                    raise StageError("the stream does not hold what its end states")
                if archive.next() is not None:
                    raise StageError("the stream goes on after its end")
                left_out = {rule: LeftOut(*pair) for rule, pair in facts["left_out"].items()}
                return files, total, str(facts["revision"]), left_out
            members += 1
            if members > max_files:
                raise StageError(f"more than {max_files} files and folders")
            target = root.joinpath(*name.split("/"))
            try:
                if content is None:
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                if total + member.size > max_bytes:
                    raise StageError(f"more than {max_bytes} bytes of content")
                target.parent.mkdir(parents=True, exist_ok=True)
                with open(target, "xb") as file:
                    shutil.copyfileobj(content, file)
            except (FileExistsError, NotADirectoryError):
                raise StageError(f"two members need the name {name!r}") from None
            if member.mode & stat.S_IXUSR:
                target.chmod(0o755)
            os.utime(target, (member.mtime, member.mtime))
            files += 1
            total += member.size
    raise StageError("the stream ended before its end record")


def _remove(folder: str) -> None:
    try:
        shutil.rmtree(folder)
    except OSError:  # the tool may have left read-only files or folders
        for parent, folders, names in os.walk(folder):
            folders[:] = [n for n in folders if not _is_redirect(os.path.join(parent, n))]
            for name in folders + names:
                path = os.path.join(parent, name)
                if not os.path.islink(path):
                    with contextlib.suppress(OSError):
                        os.chmod(path, stat.S_IRWXU)
        shutil.rmtree(folder)


@contextmanager
def unpack_tree(
    chunks: Iterable[bytes],
    *,
    max_bytes: int = 1 << 30,
    max_files: int = 100_000,
    parent: str | os.PathLike[str] | None = None,
) -> Iterator[StagedTree]:
    """Unpack a stream of :func:`pack_tree` into a new folder, and remove it afterwards.

    The block is entered only with a complete tree. ``max_bytes`` limits the content,
    ``max_files`` files and folders together. ``parent`` is where the folder is made, on storage
    of your own; the default is the system's temporary folder. The iterator is read to its end
    and closed before the block runs.

    ``StageError`` for a cut, damaged, unsafe or oversized stream; errors of the iterator pass
    through. The folder is removed on every path, with whatever the block wrote into it, so put
    results elsewhere. ``OSError`` if it cannot be removed, such as a file still open on Windows.
    """
    source = iter(chunks)
    folder: str | None = None
    try:
        # Headers and padding need room above the content itself.
        reader = _ChunkReader(source, max_bytes + max_files * 4096 + (1 << 20))
        folder = os.path.realpath(tempfile.mkdtemp(prefix="staged-", dir=parent))
        try:
            files, size, revision, left_out = _unpack(reader, Path(folder), max_bytes, max_files)
        except (StageError, OSError):
            raise
        except Exception as error:
            # Damage shows in many ways: in the archive, in its text, in the shape of the end.
            if error is reader.failure:
                raise
            raise StageError(f"the stream is cut or damaged: {error}") from error
        while reader.read():  # let the sender finish, within the limit
            pass
        _close(source)
        yield StagedTree(Path(folder), True, revision, files, size, left_out)
    finally:
        try:
            _close(source)
        finally:
            if folder is not None:
                _remove(folder)


def _close(source: Iterator[bytes]) -> None:
    close = getattr(source, "close", None)
    if close is not None:
        close()


@contextmanager
def tree_for(
    local: str | os.PathLike[str] | None,
    fetch: Callable[[], Iterable[bytes]],
    *,
    revision: str = "",
    max_bytes: int = 1 << 30,
    max_files: int = 100_000,
    parent: str | os.PathLike[str] | None = None,
) -> Iterator[StagedTree]:
    """The tree in place if it is local, else a staged copy of what ``fetch()`` streams.

    Pass ``local`` only when reading there is cheap. It is then used as it is: nothing is left
    out, nothing is removed, ``fetch`` is not called, and ``revision`` is the one you give.
    For a copy the revision is the sender's. The other arguments are those of
    :func:`unpack_tree`.
    """
    if local is None:
        with unpack_tree(fetch(), max_bytes=max_bytes, max_files=max_files, parent=parent) as tree:
            yield tree
        return
    root = Path(local)
    if not root.is_dir():
        raise NotADirectoryError(f"not a folder: {root}")
    yield StagedTree(root, False, revision, None, None, {})
