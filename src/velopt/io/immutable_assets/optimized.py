"""Put a digest of the content into the name of each file, so that browsers may keep it for good.

A file called ``app.js`` can change, so a browser has to ask for it again at every page load. A
file called ``app.5f0c2a81d3b94e67.js`` cannot: other content has another name. Only the entry
documents, whose names people type and link to, still have to be checked.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from collections.abc import Callable, Iterable, Mapping
from contextlib import suppress
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path
from posixpath import dirname, join, normpath
from typing import Any
from urllib.parse import quote, unquote, urlsplit

#: Written into the target folder: which names are current, and since when the others are not.
MANIFEST = ".assets.json"
ENTRIES = ("*.html", "favicon.ico", "robots.txt")

_FINGERPRINT = re.compile(r"\.[0-9a-f]{16}(\.[^./]*)?$")

# Where files name other files. Every alternative has one group: the reference itself.
_VALUE = r"""(?:"([^"]+)|'([^']+)|([^"'\s>)]+))"""
_ATTRIBUTE = r"""\s(?:src|href|poster|data)\s*=\s*""" + _VALUE
_URL = r"""\burl\(\s*""" + _VALUE
_IMPORT = r"""@import\s+["']([^"']+)"""
_QUOTED = r"""["'`](\.{0,2}/[^"'`\s]+)["'`]"""  # ./a.js ../a.js /a.js, as in imports
_SOURCE_MAP = r"""[#@]\s*sourceMappingURL=([^\s*]+)"""
_ICON = r""""src"\s*:\s*"([^"]+)"""
_SRCSET = re.compile(r"""\s(?:image)?srcset\s*=\s*("[^"]*"|'[^']*')""", re.IGNORECASE)
_PIECE = re.compile(r"""(?<=[\s,"'])([^\s,"'=]+)(?=[\s,"'])""")


def _any_of(*patterns: str) -> re.Pattern[str]:
    return re.compile("|".join(patterns), re.IGNORECASE)


_MARKUP = _any_of(_ATTRIBUTE, _URL, _IMPORT, _QUOTED)
_STYLE = _any_of(_URL, _IMPORT, _SOURCE_MAP)
_SCRIPT = _any_of(_QUOTED, _SOURCE_MAP)
_REFERENCES = {
    ".html": _MARKUP,
    ".svg": _MARKUP,
    ".css": _STYLE,
    ".js": _SCRIPT,
    ".mjs": _SCRIPT,
    ".webmanifest": _any_of(_ICON),
}


class AssetError(ValueError):
    """The files cannot be published under names that stand for their content."""


@dataclass(frozen=True)
class AssetBuild:
    """``names`` maps each file of the source to its published name, both with ``/``.

    ``unreferenced`` lists renamed files that no other file refers to: they are used from
    somewhere this module does not read, or not at all. ``removed`` lists the old names whose
    grace period was over.
    """

    names: Mapping[str, str]
    unreferenced: tuple[str, ...]
    removed: tuple[str, ...]


def cache_headers(path: str) -> dict[str, str]:
    """The ``Cache-Control`` header for a published file: a year without a question, or a check.

    ``no-cache`` lets the browser keep the file but makes it ask before each use, so the server
    should send an ``ETag`` with it. Use this only for files that :func:`fingerprint_tree` wrote.
    """
    if _FINGERPRINT.search(path):
        return {"Cache-Control": "public, max-age=31536000, immutable"}
    return {"Cache-Control": "no-cache"}


def fingerprint_tree(
    source: str | Path,
    target: str | Path,
    *,
    entries: Iterable[str] = ENTRIES,
    base: str = "/",
    grace: float = 7 * 86400,
    clock: Callable[[], float] = time.time,
) -> AssetBuild:
    """Write the files of ``source`` to ``target`` under names that contain their digest.

    Files that match a pattern in ``entries`` keep their names. References from one file to
    another are rewritten, and a digest covers the rewritten content: a change of an image also
    changes the name of the style sheet that shows it. ``base`` is the address at which ``target``
    is served; references that start with it are recognised.

    The same source gives the same names on every machine. Names of earlier builds stay in place
    for ``grace`` seconds after they were replaced, for pages that are still open. A file that is
    already there is never overwritten with other content; entry documents are replaced last, each
    in one step. One build at a time may write to a target.

    Raises :class:`AssetError` for files that refer to each other in a circle, for an entry that
    looks like a renamed file, and if a name is already taken by other content.
    """
    source, target, patterns = Path(source), Path(target), tuple(entries)
    if grace < 0 or not (base.startswith("/") and base.endswith("/")):
        raise ValueError("grace must not be negative, and base must start and end with /")
    if not source.is_dir() or target.resolve().is_relative_to(source.resolve()):
        raise ValueError("source must be a folder, and target must lie outside it")
    files = sorted(p.relative_to(source).as_posix() for p in source.rglob("*") if p.is_file())
    kept = {name for name in files if any(fnmatchcase(name, p) for p in patterns)}
    if MANIFEST in files or any(_FINGERPRINT.search(name) for name in kept):
        raise AssetError(f"an entry must not look like a renamed file or be called {MANIFEST}")
    tree = _Tree(source, frozenset(files), frozenset(kept), base)
    names = {name: tree.publish(name) for name in files}

    now, manifest = clock(), _read_manifest(target / MANIFEST)
    current = set(names.values())
    old: dict[str, float] = {
        **dict.fromkeys(manifest["names"].values(), now),
        **manifest["retired"],
    }
    retired = {name: since for name, since in old.items() if name not in current}
    waiting = {name: since for name, since in retired.items() if since + grace > now}
    expired = tuple(sorted(retired.keys() - waiting.keys()))
    _check_free(target, tree, names, kept)
    # The manifest goes first: a build that is interrupted leaves no file that nobody knows.
    _replace(target / MANIFEST, _as_json({"names": names, "retired": retired}))
    for name in sorted(files, key=lambda name: name in kept):
        path = target / names[name]
        if name in kept or not path.exists():
            _replace(path, tree.content[name])
    for name in expired:
        (target / name).unlink(missing_ok=True)
    if expired:
        _replace(target / MANIFEST, _as_json({"names": names, "retired": waiting}))
    unreferenced = tuple(name for name in files if name not in kept | tree.referred)
    return AssetBuild(names, unreferenced, expired)


class _Tree:
    """The files of one build. Contents are final once :meth:`publish` has returned."""

    def __init__(self, source: Path, files: frozenset[str], kept: frozenset[str], base: str):
        self.source, self.files, self.kept, self.base = source, files, kept, base
        self.content: dict[str, bytes] = {}
        self.referred: set[str] = set()
        self._names: dict[str, str] = {}
        self._open: list[str] = []

    def publish(self, name: str) -> str:
        """The published name of a file, after everything it refers to has got its own."""
        if name in self._names:
            return self._names[name]
        if name in self._open:
            circle = " -> ".join([*self._open[self._open.index(name) :], name])
            raise AssetError(f"files refer to each other in a circle: {circle}")
        self._open.append(name)
        content = (self.source / name).read_bytes()
        references = _REFERENCES.get(Path(name).suffix.lower())
        if references:
            text = content.decode("utf-8", "surrogateescape")

            def rewrite(match: re.Match[str]) -> str:
                return self._rewrite(name, match)

            if references is _MARKUP:
                text = _SRCSET.sub(lambda whole: _PIECE.sub(rewrite, whole[0]), text)
            text = references.sub(rewrite, text)
            content = text.encode("utf-8", "surrogateescape")
        self._open.pop()
        self.content[name] = content
        published = name
        if name not in self.kept:
            digest = hashlib.sha256(content).hexdigest()[:16]
            folder, _, last = name.rpartition("/")
            stem, dot, suffix = last.rpartition(".")
            last = f"{stem}.{digest}.{suffix}" if stem and dot else f"{last}.{digest}"
            published = f"{folder}/{last}" if folder else last
        self._names[name] = published
        return published

    def _rewrite(self, name: str, match: re.Match[str]) -> str:
        group = match.lastindex or 0
        reference = match[group]
        found = self._resolve(name, reference)
        if found is None or found in self.kept:
            return match[0]
        self.referred.add(found)
        path = re.split(r"[?#]", reference, maxsplit=1)[0]
        folder, slash, _ = path.rpartition("/")
        new = folder + slash + quote(self.publish(found).rpartition("/")[2])
        start = match.start(group) - match.start()
        return match[0][:start] + new + match[0][start + len(path) :]

    def _resolve(self, name: str, reference: str) -> str | None:
        """The file a reference means, or ``None`` for everything that is not one of ours."""
        try:
            parts = urlsplit(reference)
        except ValueError:
            return None
        if parts.scheme or parts.netloc or not parts.path or parts.path.endswith("/"):
            return None
        path = unquote(parts.path)
        if path.startswith("/"):
            if not path.startswith(self.base):
                return None
            path = normpath(path[len(self.base) :])
        else:
            path = normpath(join(dirname(name), path))
        return path if path in self.files else None


def _check_free(target: Path, tree: _Tree, names: Mapping[str, str], kept: set[str]) -> None:
    """Refuse before anything is written: a name that is in use never changes its content."""
    for name, published in names.items():
        path = target / published
        if name not in kept and path.exists() and path.read_bytes() != tree.content[name]:
            raise AssetError(f"{published} exists with other content")


def _read_manifest(path: Path) -> dict[str, Any]:
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"names": {}, "retired": {}}
    except ValueError as error:
        raise AssetError(f"{path.name} cannot be read: {error}") from None
    if not isinstance(manifest, dict) or not {"names", "retired"} <= manifest.keys():
        raise AssetError(f"{path.name} is not a list of names")
    return manifest


def _as_json(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, indent=1, sort_keys=True).encode()


def _replace(path: Path, content: bytes) -> None:
    """Readers see the old file or the new one, never a part."""
    path.parent.mkdir(parents=True, exist_ok=True)
    work = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        work.write_bytes(content)
        os.replace(work, path)
    except BaseException:
        with suppress(OSError):
            work.unlink()
        raise
