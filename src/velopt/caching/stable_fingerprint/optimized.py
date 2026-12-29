"""A fingerprint of settings that survives new options.

Stored results carry a digest of the settings that shaped them. With a digest over all settings,
one new option makes every stored result look outdated, although none would come out differently.
Here the settings are split into the *original* ones, which are always part of the digest, and
*later* additions. A later one enters the digest only when its value differs from the reference
value it was introduced with: the value that gives the behaviour from before the option existed.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Iterable, Mapping
from typing import Any


def _text(value: str) -> str:
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        # Two surrogate halves are written like the one character they stand for.
        raise ValueError("a text with a lone surrogate has no unambiguous encoding") from None
    return value


def _encoded(value: Any) -> Any:
    """A form in which every list starts with a tag, so that kinds cannot be mistaken."""
    kind = type(value)
    if value is None or kind is bool:
        return value
    if kind is str:
        return _text(value)
    if kind is int:
        return ["i", hex(value)]  # hex has no limit on the number of digits
    if kind is float:
        if not math.isfinite(value):
            raise ValueError("NaN and infinity cannot be part of a fingerprint")
        return ["f", value.hex()]
    if kind is bytes:
        return ["b", value.hex()]
    if kind is list or kind is tuple:
        return ["l", [_encoded(item) for item in value]]
    if kind is set or kind is frozenset:
        return ["s", sorted((_encoded(item) for item in value), key=_dump)]
    if kind is dict:
        if not all(type(key) is str for key in value):
            raise TypeError("the keys of a mapping must be str")
        return ["d", [[_text(key), _encoded(value[key])] for key in sorted(value)]]
    raise TypeError(f"cannot fingerprint a {kind.__name__}; turn it into plain values first")


def _dump(form: Any) -> str:
    return json.dumps(form, ensure_ascii=True, separators=(",", ":"))


def canonical(value: Any) -> bytes:
    """The one way to write ``value`` as bytes.

    ``None``, ``bool``, ``int``, ``float``, ``str``, ``bytes``, lists or tuples (the same), sets,
    and mappings with ``str`` keys, nested. ``1``, ``1.0``, ``True`` and ``"1"`` differ, and so
    do ``0.0`` and ``-0.0``. The order of keys and of set members does not matter. ``ValueError``
    for NaN, infinity, lone surrogates and values that contain themselves; ``TypeError`` for any
    other type, subclasses of the types above included.
    """
    try:
        return _dump(_encoded(value)).encode("ascii")
    except RecursionError:
        raise ValueError("the value contains itself or is nested too deeply") from None


class Fingerprint:
    """A declaration of the settings, and the digest that follows from it.

    ``original``
        Names that are always part of the digest. This set is never changed again.
    ``later``
        Name to reference value, for options added since. The reference is the value that gives
        the behaviour from before. It is written here and never edited: it is *not* the current
        default. It is copied when the object is made.
    ``irrelevant``
        Names that cannot affect the output, such as a number of workers. Never part of it.

    A name may be declared once only. The object is immutable and safe in any thread.
    """

    def __init__(
        self,
        original: Iterable[str],
        later: Mapping[str, Any] | None = None,
        irrelevant: Iterable[str] = (),
    ) -> None:
        if isinstance(original, str) or isinstance(irrelevant, str):
            raise TypeError("give the names as a collection, not as one str")
        self._original = frozenset(original)
        self._later = {name: canonical(value) for name, value in (later or {}).items()}
        self._irrelevant = frozenset(irrelevant)
        counted = len(self._original) + len(self._later) + len(self._irrelevant)
        if counted != len(self.declared):
            raise ValueError("a name is declared as two kinds of setting")

    @property
    def declared(self) -> frozenset[str]:
        """All names that may appear in the settings."""
        return self._original | frozenset(self._later) | self._irrelevant

    def payload(self, settings: Mapping[str, Any]) -> bytes:
        """What is digested. ``ValueError`` for an unknown or a missing setting.

        ``settings`` holds every original and every later option; irrelevant ones may be left
        out. A missing option is not the same as ``None``, so it is an error.
        """
        unknown = sorted(set(settings) - self.declared)
        if unknown:
            raise ValueError(f"undeclared settings: {', '.join(unknown)}")
        missing = sorted((self._original | set(self._later)) - set(settings))
        if missing:
            raise ValueError(f"missing settings: {', '.join(missing)}")
        part = {name: settings[name] for name in self._original}
        for name, reference in self._later.items():
            if canonical(settings[name]) != reference:
                part[name] = settings[name]
        return canonical(part)

    def of(self, settings: Mapping[str, Any]) -> str:
        """The SHA-256 of :meth:`payload`, in hexadecimal."""
        return hashlib.sha256(self.payload(settings)).hexdigest()

    def original_digest(self, values: Mapping[str, Any]) -> str:
        """The digest of the original settings alone, given exactly their names.

        It equals :meth:`of` with every later option at its reference value.
        """
        if set(values) != self._original:
            raise ValueError("give a value for each original setting and for nothing else")
        return hashlib.sha256(canonical(dict(values))).hexdigest()


def check_declaration(
    fingerprint: Fingerprint,
    program_options: Iterable[str],
    original_values: Mapping[str, Any],
    pinned_digest: str,
) -> None:
    """For a test in your project: raise ``AssertionError`` when the declaration has drifted.

    ``program_options`` are the names the program really has, read from it (the fields of its
    settings class, the options of its parser). ``original_values`` are fixed sample values for
    the original settings, and ``pinned_digest`` the digest they gave when the test was written.
    A failing pin means that stored results would be taken for outdated. It does not see an
    edited reference value; review changes to those by hand.
    """
    actual = set(program_options)
    undeclared = sorted(actual - fingerprint.declared)
    gone = sorted(fingerprint.declared - actual)
    if undeclared or gone:
        raise AssertionError(f"undeclared options: {undeclared}; declared but gone: {gone}")
    digest = fingerprint.original_digest(original_values)
    if digest != pinned_digest:
        raise AssertionError(f"the digest of the original settings changed to {digest}")
