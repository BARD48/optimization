"""Find the first JSON object or array in text that also holds prose, and decode it once.

Nothing is repaired. A value that the text ends in the middle of is reported as truncated: closing
it would invent data, and taking a complete piece out of it would return something else.
"""

from __future__ import annotations

import json
import re
from typing import Any


class JsonSearchError(ValueError):
    """The text holds no JSON object or array, or one that is refused."""


class TruncatedJson(JsonSearchError):
    """The text ends inside a JSON value."""


_SPACE = r"[ \t\n\r]*"
#: A bracket that can open a value: what follows can stand there, or the text ends.
_OPENING = re.compile(rf'\{{(?={_SPACE}(?:["}}]|\Z))|\[(?={_SPACE}(?:[\[\]{{"0-9tfnNI-]|\Z))')
#: What may be left at the place of an error if the only fault is that the text ends there: nothing,
#: the beginning of a word such as ``true``, or the beginning of a fraction or an exponent.
_CUT_WORD = "|".join(
    re.escape(word[:size])
    for word in ("true", "false", "null", "NaN", "Infinity", "-Infinity")
    for size in range(1, len(word))
)
_CUT = re.compile(rf"{_SPACE}(?:{_CUT_WORD}|(?<=[0-9])(?:\.|[eE][+-]?))?\Z")
_CUT_ESCAPE = re.compile(r"\\u[0-9a-fA-F]{0,4}\Z")

_FAR = 1 << 13  # characters


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    members = dict(pairs)
    if len(members) != len(pairs):
        raise JsonSearchError("a name is repeated in an object")
    return members


def _text_ended(text: str, error: json.JSONDecodeError) -> bool:
    """Whether the text was valid JSON up to its end."""
    if error.msg.startswith("Unterminated string"):
        return True
    if error.pos >= len(text) - 7 and _CUT_ESCAPE.search(text, max(0, len(text) - 6)):
        return True
    return _CUT.match(text, error.pos) is not None


def first_json_value(text: str, *, unique_names: bool = False) -> Any:
    """Return the first JSON object or array that stands in ``text``, decoded.

    The value may stand anywhere: after a sentence, in a code fence, in front of more text. Brackets
    of the prose are passed over, and brackets inside strings do not count. Only objects and arrays
    are found, no bare strings or numbers. Text that happens to be JSON, such as ``[1]`` for a
    footnote, is a value like any other.

    If the text ends inside a value, :class:`TruncatedJson` is raised, even if a smaller value
    inside it is complete. So a bracket of the prose that the text ends right after counts too.

    ``unique_names=True`` refuses an object in which a name is repeated, at any depth, with
    :class:`JsonSearchError`; otherwise the last value of a name counts, as in ``json.loads``.

    :class:`JsonSearchError` is also raised if there is no value, or if the first one is nested too
    deeply or holds an integer with too many digits for Python. All errors are ``ValueError``s.
    Thread-safe; it does not wait.
    """
    decoder = json.JSONDecoder(object_pairs_hook=_unique if unique_names else None)
    at = 0
    while (opening := _OPENING.search(text, at)) is not None:
        at = opening.start()
        if at > _FAR:
            # Each error counts the lines in front of it, so the front must not get long.
            text, at = text[at:], 0
        try:
            value, _ = decoder.raw_decode(text, at)
        except json.JSONDecodeError as error:
            if _text_ended(text, error):
                raise TruncatedJson("the text ends inside a JSON value") from None
        except RecursionError:
            raise JsonSearchError("the value is nested too deeply") from None
        except JsonSearchError:
            raise
        except ValueError as error:
            raise JsonSearchError(str(error)) from None
        else:
            return value
        at += 1
    raise JsonSearchError("the text holds no JSON object or array")
