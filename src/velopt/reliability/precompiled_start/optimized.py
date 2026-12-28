"""Compile Python sources when an image is built, not each time one of its copies starts.

Python stores compiled modules in ``__pycache__`` and checks them against the time of the source.
In a fresh environment that folder is empty, cannot be written, or holds files whose times no longer
match because a build tool changed them. Then every start compiles everything again. Bytecode that
carries a hash of its source (PEP 552) does not depend on times: it can be made once, at build time.
"""

from __future__ import annotations

import os
import py_compile
from collections.abc import Iterator
from dataclasses import dataclass, field
from importlib.util import MAGIC_NUMBER, cache_from_source, source_hash
from pathlib import Path

_HEADER = 16
_CHECKED, _UNCHECKED = 0b11, 0b01


@dataclass(frozen=True)
class CompileReport:
    """``failed`` maps a source to the reason why there is no bytecode for it."""

    compiled: int
    unchanged: int
    failed: dict[Path, str] = field(default_factory=dict)


def _sources(folder: Path) -> Iterator[Path]:
    """All ``*.py`` files below ``folder`` in a fixed order. Links to folders are not followed."""

    def passed_on(error: OSError) -> None:
        raise error

    for place, folders, files in os.walk(folder, onerror=passed_on):
        folders[:] = sorted(name for name in folders if name != "__pycache__")
        yield from (Path(place, name) for name in sorted(files) if name.endswith(".py"))


def _header(source: Path) -> bytes:
    """The first bytes of the bytecode that this interpreter would look for, if it is there."""
    try:
        with open(cache_from_source(source), "rb") as file:
            return file.read(_HEADER)
    except FileNotFoundError:
        return b""


def compile_tree(folder: str | os.PathLike[str], *, checked: bool = True) -> CompileReport:
    """Give every source below ``folder`` bytecode that is bound to its content.

    ``checked=True``: at each import Python reads the source and compares the hash, so changed
    sources are always noticed; only compiling is saved. ``checked=False``: Python does not look
    at the source any more. That saves reading it too, but **a source that is changed afterwards is
    ignored without a word** until this function runs again. Use it only for files that nobody
    changes, such as those in an image.

    Files whose bytecode is current are not touched, so a second run writes nothing. A source with
    a syntax error, or a place that cannot be written, does not end the run; look at ``failed``.
    The bytecode is for the interpreter that runs this, with its version and ``-O`` level.
    Raises ``OSError`` if a folder cannot be listed.
    """
    mode = py_compile.PycInvalidationMode
    wanted = mode.CHECKED_HASH if checked else mode.UNCHECKED_HASH
    flags = (_CHECKED if checked else _UNCHECKED).to_bytes(4, "little")
    compiled, unchanged, failed = 0, 0, {}
    for source in _sources(Path(folder)):
        try:
            if _header(source) == MAGIC_NUMBER + flags + source_hash(source.read_bytes()):
                unchanged += 1
                continue
            # Written to a second file and renamed, so an import never meets half of it.
            py_compile.compile(os.fspath(source), doraise=True, invalidation_mode=wanted)
            compiled += 1
        except py_compile.PyCompileError as error:
            failed[source] = error.msg.strip()
        except OSError as error:
            failed[source] = str(error)
    return CompileReport(compiled, unchanged, failed)


def stale_bytecode(folder: str | os.PathLike[str]) -> dict[Path, str]:
    """The sources that this interpreter would compile at import, or run in an old version.

    Run it with the interpreter and in the place where the program will run, for instance as the
    last step of a build; the answer should be empty. The reasons are ``missing`` (also if there is
    bytecode for another Python version only), ``other version``, ``times`` (it depends on the time
    of the source and does not match) and ``outdated`` (made from another content). With unchecked
    bytecode the last one is the dangerous case: the old version would run.
    """
    found = {}
    for source in _sources(Path(folder)):
        header = _header(source)
        reason = None
        if len(header) < _HEADER:
            reason = "missing"
        elif header[:4] != MAGIC_NUMBER:
            reason = "other version"
        elif int.from_bytes(header[4:8], "little") & 1:
            if header[8:] != source_hash(source.read_bytes()):
                reason = "outdated"
        else:
            info = source.stat()
            stamp = (int(info.st_mtime) & 0xFFFFFFFF, info.st_size & 0xFFFFFFFF)
            if header[8:] != b"".join(number.to_bytes(4, "little") for number in stamp):
                reason = "times"
        if reason:
            found[source] = reason
    return found
