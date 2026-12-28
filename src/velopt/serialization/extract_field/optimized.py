"""Read one top-level member of a JSON document without building the numbers of all the others.

The parser still reads every byte, so a damaged document is an error wherever the damage is. What
it saves is the conversion of numbers nobody asked for: they are read by a decoder whose number
hooks return a constant. Only the wanted member goes through the ordinary decoder.
"""

from __future__ import annotations

import contextlib
import json
import re
import sys
from typing import Any


class FieldError(ValueError):
    """The document is valid JSON, but it is not an object or has no such member."""


class _Missing:
    """Its one instance says "no default was given", so that ``None`` can be a default."""

    def __repr__(self) -> str:
        return "MISSING"


MISSING: Any = _Missing()
_UNSURE: Any = object()  # damaged, unusual or not worth the trouble: for the ordinary parser

_FULL = json.JSONDecoder()
# ``callable`` is the cheapest thing to do with a number's text: a C function that looks at the
# type of its argument and returns False.
_SKIP = json.JSONDecoder(parse_float=callable, parse_int=callable)

_SPACE = r"[ \t\n\r]*"
_OPEN = re.compile(_SPACE + r"\{")
_NAME = re.compile(_SPACE + r'"([^"\\\x00-\x1f]*)"' + _SPACE + ":" + _SPACE)
_AFTER = re.compile(_SPACE + "([,}])")
_END = re.compile(_SPACE + r"\Z")
_DIGITS = "0123456789"

_SHORT = 1024  # characters; below this the plain parser is as quick
_FEW = 16  # members; from here on they must be long enough to be worth a step of Python each
_LONG_MEMBER = 256  # characters


def _has_long_digit_run(text: str) -> bool:
    """Whether some digits may form an integer that ``int`` refuses, as ``json.loads`` then does.

    A run longer than the limit covers one of the places looked at, so few are looked at.
    """
    limit = sys.get_int_max_str_digits()
    if not limit:
        return False
    for at in range(limit, len(text), limit + 1):
        if text[at] in _DIGITS:
            before, after = text[at - limit : at], text[at : at + limit + 1]
            run = len(before) - len(before.rstrip(_DIGITS))
            if run + len(after) - len(after.lstrip(_DIGITS)) > limit:
                return True
    return False


def _walk(text: str, name: str) -> Any:
    """The member's value, ``MISSING`` or ``_UNSURE``. Damage may also raise ``ValueError``.

    Python takes one step for each top-level member; what is inside them is read in C.
    """
    start = _OPEN.match(text)
    if start is None or _has_long_digit_run(text):
        return _UNSURE
    at, members, found = start.end(), 0, MISSING
    while True:
        member = _NAME.match(text, at)  # does not match a name that holds an escape
        if member is None:
            return _UNSURE
        if member[1] == name:
            found, at = _FULL.raw_decode(text, member.end())
        else:
            _, at = _SKIP.raw_decode(text, member.end())
        after = _AFTER.match(text, at)
        if after is None:
            return _UNSURE
        at, members = after.end(), members + 1
        if after[1] == "}":
            return found if _END.match(text, at) else _UNSURE
        if members >= _FEW and at < members * _LONG_MEMBER:
            return _UNSURE


def extract_field(data: bytes | bytearray | str, name: str, default: Any = MISSING) -> Any:
    """Return the value of the top-level member ``name`` of a JSON object.

    The result equals ``json.loads(text)[name]``, where ``text`` is ``data`` itself or, for bytes,
    ``data`` decoded as strict UTF-8. In detail:

    - Names are compared after their escapes are resolved: ``{"\\u0061": 1}`` has a member ``a``.
      A member of a nested object, or text inside a string, is never taken for the wanted one.
    - A name that is repeated at the top level counts with its last value.
    - The value has the types ``json.loads`` gives: ``dict``, ``list``, ``str``, ``int``,
      ``float``, ``bool``, ``None``. ``NaN``, ``Infinity`` and ``-Infinity`` are accepted, and a
      number too large for a float is an infinity.
    - The whole document is checked, whether or not the member was found before the damage.

    Errors; all but the last two are ``ValueError``s:

    - ``UnicodeDecodeError``: the bytes are not strict UTF-8. Unlike ``json.loads``, this function
      does not guess UTF-16 or UTF-32 and does not let encoded surrogates pass.
    - ``json.JSONDecodeError``: ``json.loads(text)`` raises it, with the same message and position:
      truncated input, anything but whitespace after the document, an empty document, a control
      character in a string, or a byte order mark at the start (of text and also of bytes).
    - ``ValueError``: an integer anywhere in the document has more digits than
      ``sys.get_int_max_str_digits()`` allows, as in ``json.loads``. Floats have no such limit.
    - :class:`FieldError`: the document is valid, but it is not an object (a ``default`` does not
      help), or it has no such member and no ``default`` was given.
    - ``RecursionError``: the nesting is deeper than the interpreter's ``json`` module can follow.
      The depth is the interpreter's, not a number of this function.
    - ``TypeError``: ``data`` is not text or bytes, or ``name`` is not a ``str``.

    A native version may hand any document it finds unusual to this function: the answer is the
    same. Thread-safe: no state is shared. It does not wait, so async code can call it directly,
    but a large document keeps the event loop busy for as long as it takes.
    """
    if not isinstance(name, str):
        raise TypeError(f"name must be a str, not {type(name).__name__}")
    text = data if isinstance(data, str) else str(data, "utf-8")
    found = _UNSURE
    if len(text) >= _SHORT:
        with contextlib.suppress(ValueError):
            found = _walk(text, name)
    if found is _UNSURE:
        # The ordinary parser answers, or says exactly what is wrong and where.
        document = json.loads(text)
        if not isinstance(document, dict):
            raise FieldError(f"the document is {type(document).__name__}, not an object")
        found = document.get(name, MISSING)
    if found is not MISSING:
        return found
    if default is not MISSING:
        return default
    raise FieldError(f"the document has no member {name!r}")
