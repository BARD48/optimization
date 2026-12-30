"""List the stored series that no reader names, and keep all of them when in doubt.

The text of every reader (dashboard queries, alert and recording rules, scripts) is searched for
the names of series. A mistake here deletes data that somebody needs, so whatever cannot be
understood counts as reading everything.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

_NAME = re.compile(r"[a-zA-Z_:][a-zA-Z0-9_:]*")
_PART = re.compile(r"(?<=.)_(?:bucket|sum|count|total|created|gsum|gcount)\Z")
_ESCAPE = re.compile(r"\\+(?:([nrtbf])|u([0-9a-fA-F]{4})|x([0-9a-fA-F]{2}))|%([0-9a-fA-F]{2})")
# ``__name__`` is harmless only when it is compared with one full name.
_BY_PATTERN = re.compile(r"__name__(?!\s*=\s*\\*[\"'`][a-zA-Z_:][a-zA-Z0-9_:]*\\*[\"'`])")
# Places where a template cannot change which series is read.
_HARMLESS = re.compile(
    r"""\{\s*(?:[a-zA-Z_]\w*\s*(?:=~|!~|!=|=)\s*(\\*["'`])[^"'`]*\1\s*,?\s*)+\}"""  # label values
    r"""|(?<=[\w:})])\[[\w$:{}. ]{1,60}\]"""  # the length of a range
    r"""|\{\{-?\s*\$(?:labels\.\w+|value)\b[^{}]*\}\}"""  # the text of an alert
    r"""|legendFormat"?\s*[:=]\s*"[^"\n]*\""""
)
_TEMPLATE = re.compile(
    r"\$[\w{(][\w.]*|\{\{[^{}]*\}\}|\[\[\w+\]\]|%(?:\(\w+\))?s"
    r"|\{\s*[a-zA-Z_][^{}\s\"=,]*\s*\}"
    r"|(?<![\w:])(?<!:\s)\{\s*\}"  # but not ``up{}``, and not an empty object in JSON
)


@dataclass(frozen=True)
class SeriesReport:
    """``drop`` is what nobody reads. ``keep`` gives a reason for every other name.

    ``doubts`` lists the readers that were not understood. While there is one, ``drop`` is empty.
    """

    drop: tuple[str, ...]
    keep: Mapping[str, str]
    doubts: tuple[str, ...]


def _family(name: str) -> str:
    """The name without the ending that a histogram, a summary or a counter adds to it."""
    return _PART.sub("", name)


def _decoded(text: str) -> str:
    """The text without JSON and URL escapes, in which ``\\nup`` would look like a name ``nup``."""

    def character(match: re.Match[str]) -> str:
        code = match[2] or match[3] or match[4]
        return chr(int(code, 16)) if code else " "

    return _ESCAPE.sub(character, text)


def _doubt(text: str | None) -> str | None:
    """Why this reader may read series that its text does not name, or ``None``."""
    if text is None:
        return "cannot be read"
    if not text.strip():
        return "is empty"
    plain = _decoded(text)
    if _BY_PATTERN.search(plain):
        return "picks series by a pattern"
    template = _TEMPLATE.search(_HARMLESS.sub(" ", plain))
    return f"is filled in later: {template[0]}" if template else None


def _pieces(words: Iterable[str], stored: Iterable[str]) -> set[str]:
    """Words such as ``_total`` or ``http_`` that a program could put together to a stored name."""
    loose = {word for word in words if word.startswith("_") or word.endswith("_")}
    ends = tuple(word for word in loose if word.startswith("_"))
    starts = tuple(word for word in loose if word.endswith("_"))
    names = [name for name in stored if name.endswith(ends) or name.startswith(starts)]
    return {
        word
        for word in loose
        if any(name != word and (name.endswith(word) or name.startswith(word)) for name in names)
    }


def unread_series(stored: Iterable[str], readers: Mapping[str, str | None]) -> SeriesReport:
    """Tell which of the ``stored`` names none of the ``readers`` mentions.

    ``readers`` maps a label to the text of everything that reader asks for, or to ``None`` when it
    is known to exist but cannot be read. No reader at all counts as a doubt as well. The parts of
    a histogram, a summary or a counter stay or go together. A pure function; raises nothing.
    """
    names = sorted(set(stored))
    doubts = [] if readers else ["no reader is known"]
    words_of = {
        label: {*_NAME.findall(text or ""), *_NAME.findall(_decoded(text or ""))}
        for label, text in readers.items()
    }
    pieces = _pieces(set().union(*words_of.values()), names)
    read_by: dict[str, str] = {}
    for label, words in words_of.items():
        reason = _doubt(readers[label])
        if reason is None and words & pieces:
            reason = f"may build a name from {min(words & pieces)}"
        if reason is not None:
            doubts.append(f"{label} {reason}")
        for word in words:
            read_by.setdefault(word, label)
            read_by.setdefault(_family(word), label)
    if doubts:
        return SeriesReport((), dict.fromkeys(names, f"in doubt: {doubts[0]}"), tuple(doubts))
    keep: dict[str, str] = {}
    for name in names:
        reader = read_by.get(name) or read_by.get(_family(name))
        if reader is not None:
            keep[name] = f"read by {reader}"
        elif not _NAME.fullmatch(name):
            keep[name] = "its name cannot be searched for"
    return SeriesReport(tuple(name for name in names if name not in keep), keep, ())


def now_needed(dropped: Iterable[str], readers: Mapping[str, str | None]) -> Mapping[str, str]:
    """The names on a drop list that are read today, with the reason. Empty means: still right.

    Run it in the tests of the project that holds the readers, so that a new dashboard cannot ask
    for a series that is thrown away.
    """
    return unread_series(dropped, readers).keep
