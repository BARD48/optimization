"""Figures of two runs may be compared if both did the same with the same, and say so.

"Twice as fast as last week" is often a smaller data set, another setting or a new library. So a
run stores a manifest next to its figures: a digest of its data, its settings, the versions it used
and the class of machine. Two manifests that differ in anything not declared beforehand are not
comparable, and neither are two of which one leaves something out.
"""

from __future__ import annotations

import contextlib
import getpass
import hashlib
import json
import os
import platform
import re
from collections.abc import Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any

#: The parts of a manifest. A difference is named as "settings.workers".
PARTS = ("settings", "versions", "machine")

Value = str | int | float | bool

_PATH = re.compile(r"(^|[\s=:,;\"'(])(/[^/\s]|~[\\/]|\\\\|[A-Za-z]:[\\/])")


class NotComparable(ValueError):
    """The runs differ in something that was not allowed to differ, or do not tell."""


def digest_data(parts: Iterable[bytes]) -> str:
    """A digest of the data in order. Where one part ends and the next begins matters as well."""
    digest = hashlib.sha256()
    for part in parts:
        digest.update(len(part).to_bytes(8, "little"))
        digest.update(part)
    return digest.hexdigest()


def machine_class() -> dict[str, Value]:
    """What a machine is, and not which one: no name of the host or the user, and no path."""
    return {
        "system": platform.system(),
        "architecture": platform.machine().lower().replace("amd64", "x86_64"),
        "processors": os.cpu_count() or 0,
    }


def _names_of_this_machine() -> set[str]:
    names = {platform.node(), platform.node().partition(".")[0]}
    with contextlib.suppress(OSError, KeyError, ImportError):  # a user may have no name
        names.add(getpass.getuser())
    return {name.lower() for name in names if len(name) > 2}


def _private(value: str, own_names: Collection[str]) -> str | None:
    if "://" in value:
        return "an address"
    if _PATH.search(value):
        return "a path"
    words = {value.lower(), *re.split(r"[^\w.-]+", value.lower())}
    return None if words.isdisjoint(own_names) else "the name of this machine or its user"


def _checked(part: str, values: Mapping[str, Any], own_names: Collection[str]) -> dict[str, Value]:
    for name, value in values.items():
        if not isinstance(name, str) or not name:
            raise ValueError(f"{part}: names must be text, not {name!r}")
        if not isinstance(value, Value):
            raise ValueError(f"{part}.{name} must be text, a number or true or false: {value!r}")
        if value != value or value in (float("inf"), float("-inf")):
            raise ValueError(f"{part}.{name} must be finite")
        for text in (name, value):
            found = _private(text, own_names) if isinstance(text, str) else None
            if found:
                raise ValueError(f"{part}.{name} looks like {found}; leave it out of a manifest")
    return dict(values)


@dataclass(frozen=True)
class RunManifest:
    """What a run did. Store ``to_json()`` next to its figures.

    ``data`` is a digest, for example from :func:`digest_data`. ``settings`` holds everything that
    you could have chosen differently; ``versions`` those of the libraries that do the work. The
    interpreter and the class of machine are filled in. ``ValueError`` for values that are not
    simple, or that look like a path, an address, or the name of this machine or its user.
    """

    data: str
    settings: Mapping[str, Value]
    versions: Mapping[str, Value] = field(default_factory=dict)
    machine: Mapping[str, Value] = field(default_factory=machine_class)

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[0-9a-f]{16,}", self.data):
            raise ValueError("data must be a digest in hexadecimal, not the name of a data set")
        python = {"python": platform.python_version()}
        object.__setattr__(self, "versions", {**python, **self.versions})
        own_names = _names_of_this_machine()
        for part in PARTS:
            object.__setattr__(self, part, _checked(part, getattr(self, part), own_names))

    def to_json(self) -> str:
        """One line, the same for equal manifests."""
        body = {"data": self.data, **{part: getattr(self, part) for part in PARTS}}
        return json.dumps(body, sort_keys=True, ensure_ascii=False)


@dataclass(frozen=True)
class ManifestComparison:
    """``reasons`` say why the runs are not comparable. ``allowed`` lists permitted differences."""

    reasons: tuple[str, ...]
    allowed: tuple[str, ...]

    @property
    def comparable(self) -> bool:
        return not self.reasons

    def require(self) -> None:
        """Raise :class:`NotComparable` with all reasons if there is one."""
        if self.reasons:
            raise NotComparable("; ".join(self.reasons))


def _fields(text: str) -> tuple[set[str], dict[str, Any]]:
    """Which parts a stored manifest has, and its fields by name as in "settings.workers"."""
    body = json.loads(text)
    if not isinstance(body, dict):
        raise ValueError("a manifest is a JSON object")
    parts = {part: body[part] for part in PARTS if isinstance(body.get(part), dict)}
    fields = {f"{part}.{name}": value for part, own in parts.items() for name, value in own.items()}
    return set(parts), {"data": body.get("data"), **fields}


def compare_manifests(
    first: RunManifest | str, second: RunManifest | str, *, allow: Collection[str] = ()
) -> ManifestComparison:
    """Compare two manifests, given as objects or as the stored text.

    ``allow`` names the fields that may differ, usually the one under test: ``["versions.numpy"]``.
    A field that only one of them has makes them not comparable, also if it is allowed: a value
    that was not written down could be anything. ``ValueError`` for an allowed field that neither
    has, because it is probably misspelt, and for text that is no manifest.
    """
    if isinstance(allow, str):
        raise ValueError("allow is a list of names, not one name")
    (our_parts, ours), (their_parts, theirs) = (
        _fields(run if isinstance(run, str) else run.to_json()) for run in (first, second)
    )
    unknown = sorted(set(allow) - set(ours) - set(theirs))
    if unknown:
        raise ValueError(f"no run has {', '.join(unknown)}")
    found = [
        (part, True, _missing(part, part in our_parts, part in their_parts))
        for part in PARTS
        if part not in our_parts & their_parts
    ]
    found += _differences(ours, theirs)
    return ManifestComparison(
        reasons=tuple(text for name, missing, text in found if missing or name not in allow),
        allowed=tuple(text for name, missing, text in found if not missing and name in allow),
    )


def _missing(name: str, in_first: bool, in_second: bool) -> str:
    where = "the second run" if in_first else "the first run" if in_second else "both runs"
    return f"{name} is missing in {where}"


def _differences(
    ours: Mapping[str, Any], theirs: Mapping[str, Any]
) -> Iterator[tuple[str, bool, str]]:
    for name in sorted({*ours, *theirs}):
        a, b = ours.get(name), theirs.get(name)
        if a is None or b is None:
            yield name, True, _missing(name, a is not None, b is not None)
        elif type(a) is not type(b) or a != b:  # 1, 1.0 and true are equal in Python
            shown = (f"{a:.8}", f"{b:.8}") if name == "data" else (repr(a), repr(b))
            yield name, False, f"{name}: {shown[0]} and {shown[1]}"
