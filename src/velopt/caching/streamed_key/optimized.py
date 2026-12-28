"""Hash the relevant fields of a request where they are, without copying the request.

The usual key for a large request is a deep copy, minus the fields that do not matter, dumped as
JSON and hashed. That builds the whole request twice more in memory to get 32 bytes. Here the named
fields are walked once and fed to the hash piece by piece.
"""

from __future__ import annotations

import hashlib
from collections.abc import Collection, Mapping

#: About so many characters are collected before they are encoded and hashed.
_PIECE = 1 << 16


class UnknownField(ValueError):
    """The request has a field that nobody has declared as relevant or ignored."""


class _Stream:
    """Writes type, length and content, so that no two values give the same stream.

    Short texts are joined before they are hashed: one call for each of them would cost more than
    the hashing itself.
    """

    def __init__(self) -> None:
        self.digest = hashlib.sha256()
        self._waiting: list[str] = []
        self._size = 0

    def feed(self, value: object) -> None:
        if isinstance(value, str):
            plain = value if type(value) is str else str.__str__(value)
            if len(plain) > _PIECE:
                self.write(f"s{len(plain)}:")
                for start in range(0, len(plain), _PIECE):
                    self.write(plain[start : start + _PIECE])
            else:
                self.write(f"s{len(plain)}:{plain}")
        elif isinstance(value, Mapping):
            self.write(f"m{len(value)}:")
            for name in value:
                if not isinstance(name, str):
                    raise TypeError(f"field names must be text, not {type(name).__name__}")
            for name in sorted(value):
                self.write(f"s{len(name)}:{name}")
                self.feed(value[name])
        elif isinstance(value, list | tuple):
            self.write(f"l{len(value)}:")
            for item in value:
                self.feed(item)
        elif value is None:
            self.write("N")
        elif isinstance(value, bool):
            self.write("T" if value else "F")
        elif isinstance(value, int):
            self.write(f"i{int.__format__(value, 'x')};")
        elif isinstance(value, float):
            self.write(f"f{float.__repr__(value)};")
        elif isinstance(value, bytes | bytearray | memoryview):
            view = memoryview(value)
            self.write(f"b{view.nbytes}:")
            self.flush()
            self.digest.update(view if view.c_contiguous else view.tobytes())
        else:
            raise TypeError(f"cannot make a key from a {type(value).__name__}")

    def write(self, text: str) -> None:
        self._waiting.append(text)
        self._size += len(text) + 16  # 16 stands for the item in the list
        if self._size > _PIECE:
            self.flush()

    def flush(self) -> None:
        self.digest.update("".join(self._waiting).encode("utf-8", "surrogatepass"))
        self._waiting.clear()
        self._size = 0


def digest_fields(
    request: Mapping[str, object],
    relevant: Collection[str],
    *,
    ignored: Collection[str] = (),
    strict: bool = True,
    version: str = "",
) -> str:
    """A hexadecimal key that is equal for requests whose ``relevant`` fields are equal.

    Values may be ``None``, numbers, text, bytes, and lists and mappings of them; the order of a
    mapping does not matter, a tuple counts as a list, and ``1``, ``1.0``, ``"1"`` and ``True``
    differ. A field that is missing is not the same as one that is ``None``.

    With ``strict``, a field that is neither relevant nor ignored raises :class:`UnknownField`, so
    that a field added later is not silently left out of the key. Change ``version`` when the code
    that computes the answer changes. Pure and thread-safe.
    """
    if isinstance(relevant, str) or isinstance(ignored, str):
        raise ValueError("relevant and ignored are collections of names, not one text")
    fields = sorted(set(relevant))
    both = set(fields).intersection(ignored)
    if both:
        raise ValueError(f"relevant and ignored at once: {', '.join(sorted(both))}")
    if strict:
        unknown = request.keys() - set(fields) - set(ignored)
        if unknown:
            names = ", ".join(sorted(map(str, unknown)))
            raise UnknownField(f"neither relevant nor ignored: {names}")
    stream = _Stream()
    stream.feed(version)
    for name in fields:
        stream.feed(name)
        if name in request:
            stream.write("=")
            stream.feed(request[name])
        else:
            stream.write("-")
    stream.flush()
    return stream.digest.hexdigest()
