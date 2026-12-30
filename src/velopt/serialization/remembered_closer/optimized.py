"""Remember where the next closer is, instead of searching for it at every opener.

A parser that goes from left to right looks forward for the closing mark whenever it meets an
opening one. Many openers without a closer then search the rest of the text again and again, which
is quadratic. The position found last stays the answer until the scan has passed it, and "there is
none left" stays true for good. The scan and every cursor only move forward, so all searches
together read the text a fixed number of times.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass


class Cursor:
    """The first position at or after a point that only moves forward.

    ``search(start)`` must return the first position ``>= start`` that qualifies, or a negative
    number if there is none. Whether a position qualifies must not depend on ``start``: only then
    is an earlier answer still right. A rule that does depend on it needs a cursor of its own.

    One cursor serves one forward scan; it is not safe to share between threads.
    """

    __slots__ = ("_asked", "_found", "_over", "_search")

    def __init__(self, search: Callable[[int], int]) -> None:
        self._search = search
        self._asked = 0
        self._found = -1  # nothing known yet
        self._over = False

    def at_or_after(self, start: int) -> int:
        """Return the position, or -1. ``ValueError`` if ``start`` is smaller than before."""
        if start < self._asked:
            raise ValueError(f"the cursor was at {self._asked} and cannot go back to {start}")
        self._asked = start
        if self._over:
            return -1
        if self._found < start:
            self._found = self._search(start)
            if self._found < 0:
                self._over = True
                return -1
        return self._found


@dataclass(frozen=True)
class Pair:
    """A kind of span: what opens it, what closes it, and two optional rules.

    ``tight``: the closer must not follow whitespace. ``one_line``: the content holds no line
    break. Neither mark may be empty or hold a backslash; the name ``"text"`` is taken.
    """

    name: str
    opener: str
    closer: str
    tight: bool = False
    one_line: bool = False

    def __post_init__(self) -> None:
        if self.name == "text":
            raise ValueError('"text" is the kind of everything outside the pairs')
        for mark in (self.opener, self.closer):
            if not mark or "\\" in mark:
                raise ValueError(f"a mark must be non-empty and without a backslash: {mark!r}")


@dataclass(frozen=True)
class Span:
    """A piece of the result: ``kind`` is ``"text"`` or the name of a pair."""

    kind: str
    text: str


DEFAULT_PAIRS = (
    Pair("code", "`", "`", one_line=True),
    Pair("strong", "**", "**", tight=True),
    Pair("link", "[[", "]]", one_line=True),
)


def _closer_search(text: str, pair: Pair) -> Callable[[int], int]:
    closer, tight = pair.closer, pair.tight

    def search(start: int) -> int:
        # Escapes and "tight" are facts about the position alone, so they are part of the search.
        at = text.find(closer, start)
        while at >= 0:
            slash = at
            while slash and text[slash - 1] == "\\":
                slash -= 1
            if not (at - slash) % 2 and not (tight and text[at - 1].isspace()):
                return at
            at = text.find(closer, at + 1)
        return -1

    return search


def scan_markup(text: str, pairs: Sequence[Pair] = DEFAULT_PAIRS) -> list[Span]:
    """Split ``text`` into plain pieces and the contents of pairs, from left to right.

    At each position:

    - A backslash makes the next character plain text and is dropped. A backslash at the very end
      stays.
    - Otherwise the pairs are tried in the order given. A pair matches if its opener is here and a
      closer follows after at least one character of content. The closer is the first one that
      is not escaped (an odd number of backslashes before it) and keeps the pair's rules.
    - If no pair matches, the character is plain text.

    The content of a span is taken as it stands, escapes included, and is not scanned again.
    Neighbouring plain characters form one span. The work is linear in the length of the text,
    times the number of pairs. No state is kept between calls.
    """
    closers = [Cursor(_closer_search(text, pair)) for pair in pairs]
    # "No line break inside" depends on where the content begins, so it cannot be part of the
    # closer search. The next line break has a cursor of its own instead.
    breaks = [Cursor(lambda start: text.find("\n", start)) for _ in pairs]
    spans: list[Span] = []
    plain: list[str] = []
    at, kept, length = 0, 0, len(text)  # text[kept:at] is plain and not yet collected
    while at < length:
        if text[at] == "\\" and at + 1 < length:
            plain.append(text[kept:at])
            kept = at + 1  # the escaped character belongs to the plain text
            at += 2
            continue
        for number, pair in enumerate(pairs):
            if not text.startswith(pair.opener, at):
                continue
            content = at + len(pair.opener)
            end = closers[number].at_or_after(content + 1)
            if end < 0:
                continue
            if pair.one_line and 0 <= breaks[number].at_or_after(content) < end:
                continue
            plain.append(text[kept:at])
            if before := "".join(plain):
                spans.append(Span("text", before))
            plain = []
            spans.append(Span(pair.name, text[content:end]))
            at = kept = end + len(pair.closer)
            break
        else:
            at += 1
    plain.append(text[kept:])
    if rest := "".join(plain):
        spans.append(Span("text", rest))
    return spans
