"""Read one top-level member of a JSON document that a compiled scanner has checked as a whole.

The scanner builds nothing: it steps over the document, checks every byte, and says where the
wanted value starts and ends. Python then decodes that piece. For whatever the scanner does not want
to judge, and where it is not installed, ``json.loads`` reads the original document.
"""

from __future__ import annotations

import json
from typing import Any

try:
    from velopt import _native
except ImportError:  # the extension is optional
    _native = None  # type: ignore[assignment]


class FieldError(ValueError):
    """The document is valid JSON, but it is not an object or has no such member."""


#: "No default was given", so that ``None`` can be one.
MISSING: Any = type("Missing", (), {"__repr__": lambda self: "MISSING"})()


def native_available() -> bool:
    """Whether the compiled extension is installed. The answers do not depend on it."""
    return _native is not None


def _missing(name: str, default: Any) -> Any:
    if default is MISSING:
        raise FieldError(f"the document has no member {name!r}")
    return default


def _with_json(data: Any, name: str, default: Any) -> Any:
    """The answer, or exactly the usual exception, from the ordinary parser."""
    document = json.loads(data if isinstance(data, str) else str(data, "utf-8"))
    if not isinstance(document, dict):
        raise FieldError(f"the document is {type(document).__name__}, not an object")
    return document[name] if name in document else _missing(name, default)


def _utf8(data: Any) -> bytes | None:
    """The document as ``bytes``, which nobody can change while the scanner reads them."""
    if isinstance(data, str):
        try:
            return data.encode()
        except UnicodeEncodeError:  # half a surrogate pair, which only ``json`` lets pass
            return None
    return bytes(data) if isinstance(data, bytes | bytearray) else None


def extract_field(data: bytes | bytearray | str, name: str, default: Any = MISSING) -> Any:
    """Return the value of the top-level member ``name`` of a JSON object.

    The contract is that of ``velopt.serialization.extract_field``, with and without the extension:

    - The result equals ``json.loads(text)[name]``, where ``text`` is ``data``, or ``data`` decoded
      as strict UTF-8. Names are compared after their escapes are resolved, the last of repeated
      names counts, and a member of a nested object is never taken for the wanted one.
    - The whole document is checked. Damage anywhere raises what ``json.loads`` raises, with the
      same message and position: ``json.JSONDecodeError``, ``UnicodeDecodeError``, ``ValueError``
      for an integer with too many digits, ``RecursionError`` for nesting that is too deep.
    - :class:`FieldError`: the document is valid, but it is not an object, or it has no such member
      and no ``default`` was given.
    - ``TypeError``: ``data`` is not text or bytes, or ``name`` is not a ``str``.

    The scanner declines documents that are damaged, that nest more than 200 levels or that hold
    integers of more than 640 digits, among others; they are then parsed from the start. The one
    visible difference: nesting of up to 200 levels is read even if the caller has nearly used up
    Python's recursion limit.

    Thread-safe. The scanner works without the interpreter lock, so other threads go on. It does
    not wait, but on an event loop a very large document belongs in a thread.
    """
    if not isinstance(name, str):
        raise TypeError(f"name must be a str, not {type(name).__name__}")
    raw = None if _native is None else _utf8(data)
    span = None if raw is None else _native.find_member(raw, name)
    if raw is None or span is None:
        return _with_json(data, name, default)
    start, end = span
    if start < 0:
        return _missing(name, default)
    return json.loads(str(raw[start:end], "utf-8"))
