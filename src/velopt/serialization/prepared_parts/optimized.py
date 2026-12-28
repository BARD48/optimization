"""Write a JSON document around large members that need no escaping.

A serializer looks at every character of a string to see whether it must be escaped, copies the
string into the document, and then the document is copied once more into bytes. Base64 needs none of
that: its bytes can be joined into the finished text of the rest.
"""

from __future__ import annotations

import json
import secrets
from collections.abc import Callable
from typing import Any

#: Characters that JSON writes as they are, with any option: printable ASCII but ``"`` and ``\``.
_SAFE = bytes(code for code in range(0x20, 0x7F) if code not in b'"\\')


class Prepared:
    """The content of a JSON string that is known to need no escaping, such as base64.

    ``data`` is text or ASCII bytes. It is checked once, here; anything that JSON would escape (a
    quote, a backslash, a control character, a character outside ASCII) raises ``ValueError``. Pass
    such text to the serializer as an ordinary ``str``. One instance can be used in many documents
    and by many threads.
    """

    __slots__ = ("data",)

    def __init__(self, data: bytes | bytearray | str) -> None:
        self.data = data.encode("utf-8", "surrogatepass") if isinstance(data, str) else bytes(data)
        unsafe = self.data.translate(None, _SAFE)
        if unsafe:
            raise ValueError(f"{len(unsafe)} of the bytes need escaping, first {unsafe[:1]!r}")

    def __repr__(self) -> str:
        return f"Prepared({len(self.data)} bytes)"


def join_document(
    document: Any, *, default: Callable[[Any], Any] | None = None, **options: Any
) -> bytes:
    """Return ``document`` as JSON bytes. It may hold :class:`Prepared` values at any depth.

    The result equals ``json.dumps(document, default=default, **options).encode()`` with every
    ``Prepared`` replaced by a ``str`` of the same content. ``options`` are those of ``json.dumps``
    (``ensure_ascii``, ``separators``, ``sort_keys``, ``indent``...). A ``Prepared`` can be a value
    but not a name.

    Raises what ``json.dumps`` raises, and ``UnicodeEncodeError`` for lone surrogates when
    ``ensure_ascii`` is false. Thread-safe; it does not wait.
    """
    while True:
        # The serializer writes a random word where a large member belongs.
        word = secrets.token_hex(16)
        found: list[bytes] = []

        def stand_in(value: Any, word: str = word, found: list[bytes] = found) -> Any:
            if isinstance(value, Prepared):
                found.append(value.data)
                return word
            if default is None:
                raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")
            return default(value)

        pieces = json.dumps(document, default=stand_in, **options).split(f'"{word}"')
        if len(pieces) == len(found) + 1:  # else the document itself holds that word: another one
            break
    parts = [pieces[0].encode()]
    for data, piece in zip(found, pieces[1:], strict=True):
        parts += (b'"', data, b'"', piece.encode())
    return b"".join(parts)
