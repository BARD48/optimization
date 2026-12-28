"""See what a build sends to its builder before it is sent.

A builder gets the whole folder unless a file of patterns, such as ``.dockerignore``, keeps things
out: environments, history, caches, test data, and now and then a password. This module applies the
patterns as the builder would, without starting it. It reports what is left, checks that nothing
needed is missing, and names files that look like secrets.

The rules, a subset of those of ``.dockerignore``:

- One pattern in a line. Empty lines and lines that begin with ``#`` are skipped.
- A pattern is matched against the whole path from the root, with ``/`` between the parts. A
  leading or trailing ``/`` makes no difference: ``/build/`` is ``build``, a file or a folder.
- ``*`` stands for any characters and ``?`` for one, neither of them for ``/``. ``**`` as a whole
  part stands for any number of parts, also none.
- A pattern that matches a folder holds for everything in it.
- ``!`` in front of a pattern brings back what an earlier line has excluded. The last line that
  matches decides.
"""

from __future__ import annotations

import os
import posixpath
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from fnmatch import fnmatchcase

#: Names of files and folders that often hold secrets, in lower case.
SECRET_NAMES = (
    ".env", ".env.*", "*.pem", "*.key", "*.p12", "*.pfx", "*.jks", "*.kdbx", "id_rsa", "id_dsa",
    "id_ecdsa", "id_ed25519", ".netrc", ".pgpass", ".pypirc", ".npmrc", ".git-credentials",
    "credentials", "credentials.*", "secrets", "secrets.*", "*.tfstate", ".ssh", ".aws", ".gnupg",
)  # fmt: skip
#: Endings of files that only show what a secret file looks like.
_HARMLESS = (".example", ".sample", ".template")


class _Rule:
    def __init__(self, line: str) -> None:
        self.text = line
        self.brings_back = line.startswith("!")
        pattern = posixpath.normpath(line.removeprefix("!").strip().strip("/") or ".")
        if re.search(r"[\[\]\\]", pattern) or pattern.split("/")[0] == "..":
            raise ValueError(f"not supported in a pattern: brackets, backslashes, '..': {line!r}")
        self.parts = pattern.split("/")
        if any("**" in part and part != "**" for part in self.parts):
            raise ValueError(f"'**' must stand alone between slashes: {line!r}")
        self._steps = [re.compile(_step(part)) for part in self.parts]
        whole = "".join("(?:.*/)?" if part == "**" else _step(part) + "/" for part in self.parts)
        if self.parts[-1] == "**":
            whole = whole.removesuffix("(?:.*/)?") + ".*/"
        self._whole = re.compile(whole)

    def matches(self, path: str) -> bool:
        return self._whole.fullmatch(path + "/") is not None

    def may_match_below(self, folder: str) -> bool:
        names = folder.split("/")
        for part, step, name in zip(self.parts, self._steps, names, strict=False):
            if part == "**":
                return True
            if not step.fullmatch(name):
                return False
        return len(self.parts) > len(names)


def _step(part: str) -> str:
    return "".join({"*": "[^/]*", "?": "[^/]"}.get(sign) or re.escape(sign) for sign in part)


class IgnoreRules:
    """The lines of an ignore file, or its whole text.

    Raises ``ValueError`` for a pattern outside of the documented subset.
    """

    def __init__(self, lines: Iterable[str]) -> None:
        stripped = (
            line.strip() for line in (lines.splitlines() if isinstance(lines, str) else lines)
        )
        rules = [_Rule(line) for line in stripped if line and not line.startswith("#")]
        self._rules = [rule for rule in rules if rule.parts != ["."]]  # the root itself stays

    def excluded_by(self, path: str) -> str | None:
        """The line that keeps ``path`` out, or ``None`` if it is sent. ``path`` uses ``/``."""
        hits: frozenset[int] = frozenset()
        parts = path.split("/")
        for length in range(1, len(parts) + 1):
            hits = self._hits("/".join(parts[:length]), hits)
        return self._decide(hits)

    def _hits(self, path: str, above: frozenset[int]) -> frozenset[int]:
        """Numbers of the rules that match ``path`` or a folder above it."""
        return above.union(
            number
            for number, rule in enumerate(self._rules)
            if number not in above and rule.matches(path)
        )

    def _decide(self, hits: frozenset[int]) -> str | None:
        if not hits or self._rules[max(hits)].brings_back:
            return None
        return self._rules[max(hits)].text

    def _may_bring_back(self, folder: str, hits: frozenset[int]) -> bool:
        """Whether a rule after the deciding one could still match something in ``folder``."""
        return any(
            rule.brings_back and rule.may_match_below(folder)
            for rule in self._rules[max(hits) + 1 :]
        )


@dataclass(frozen=True)
class ContextReport:
    files: Mapping[str, int]  #: what is sent: path -> bytes
    #: What is not: path -> the line that decided. A folder stands for everything in it.
    excluded: Mapping[str, str]
    missing: Mapping[str, str] = field(default_factory=dict)  #: required path -> reason
    suspicious: tuple[str, ...] = ()  #: sent, and named like a secret
    max_bytes: int | None = None

    @property
    def total_bytes(self) -> int:
        return sum(self.files.values())

    def by_entry(self) -> list[tuple[str, int]]:
        """Bytes sent for each file or folder directly below the root, the largest first."""
        sums: dict[str, int] = {}
        for path, size in self.files.items():
            entry = path.split("/", 1)[0]
            sums[entry] = sums.get(entry, 0) + size
        return sorted(sums.items(), key=lambda item: (-item[1], item[0]))

    @property
    def problems(self) -> list[str]:
        """Everything that should stop a build, in words. Empty if all is well."""
        found = [f"required, but {reason}: {path}" for path, reason in self.missing.items()]
        found += [f"looks like a secret: {path}" for path in self.suspicious]
        if self.max_bytes is not None and self.total_bytes > self.max_bytes:
            found.append(f"{self.total_bytes} bytes are more than the limit of {self.max_bytes}")
        return found


def context_report(
    root: str | os.PathLike[str],
    lines: Iterable[str] = (),
    *,
    required: Iterable[str] = (),
    max_bytes: int | None = None,
    secret_names: Iterable[str] = SECRET_NAMES,
) -> ContextReport:
    """What a build of the folder ``root`` would send, with the ``lines`` of an ignore file.

    ``required`` names files the build needs; each that is not sent is in ``missing``. Folders
    that are excluded as a whole are not even looked into. Symbolic links count as themselves and
    are not followed. Contents are not read, only names and sizes.

    Raises ``ValueError`` for a pattern outside of the documented subset and ``OSError`` for a
    folder that cannot be listed.
    """
    rules, base = IgnoreRules(lines), os.fspath(root)
    files: dict[str, int] = {}
    excluded: dict[str, str] = {}
    waiting: list[tuple[str, frozenset[int]]] = [("", frozenset())]
    while waiting:
        folder, above = waiting.pop()
        with os.scandir(os.path.join(base, folder)) as entries:
            for entry in sorted(entries, key=lambda entry: entry.name):
                path = f"{folder}/{entry.name}" if folder else entry.name
                hits = rules._hits(path, above)
                line = rules._decide(hits)
                if entry.is_dir(follow_symlinks=False):
                    if line is None or rules._may_bring_back(path, hits):
                        waiting.append((path, hits))
                    else:
                        excluded[path] = line
                elif line is None:
                    files[path] = entry.stat(follow_symlinks=False).st_size
                else:
                    excluded[path] = line
    names = tuple(secret_names)
    missing = {}
    for path in (posixpath.normpath(path) for path in required):
        if path not in files:
            line = rules.excluded_by(path)
            there = os.path.lexists(os.path.join(base, path))
            missing[path] = f"excluded by {line!r}" if line and there else "not a file here"
    return ContextReport(
        files=dict(sorted(files.items())),
        excluded=dict(sorted(excluded.items())),
        missing=missing,
        suspicious=tuple(sorted(path for path in files if _looks_secret(path, names))),
        max_bytes=max_bytes,
    )


def _looks_secret(path: str, names: tuple[str, ...]) -> bool:
    lowered = path.lower()
    return not lowered.endswith(_HARMLESS) and any(
        fnmatchcase(part, name) for part in lowered.split("/") for name in names
    )
