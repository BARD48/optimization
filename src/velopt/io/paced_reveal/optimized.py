"""Reveal text that arrives in large irregular pieces gradually, as a reader can follow it.

Each piece is spread over about the time that passed since the piece before, within a lowest and a
highest speed. When the backlog grows too large, the speed rises, so that no lasting delay builds.
A cut never falls inside a character that consists of several code points.

A pure state machine: it never waits and reads no clock. Every time is passed in, in seconds.
"""

from __future__ import annotations

import unicodedata

_ZERO_WIDTH_JOINER = "\u200d"


def _joins(code: int) -> bool:
    """Code points that belong to the one before them without being marks."""
    return (
        code in (0x200C, 0x200D)
        or 0x1F3FB <= code <= 0x1F3FF  # skin tones
        or 0xE0020 <= code <= 0xE007F  # tags, used in flags
        or 0x1160 <= code <= 0x11FF  # Hangul vowels and finals
        or 0xD7B0 <= code <= 0xD7FF
    )


def _regional(code: int) -> bool:
    return 0x1F1E6 <= code <= 0x1F1FF


def _is_boundary(text: str, at: int) -> bool:
    before, after = text[at - 1], text[at]
    if unicodedata.category(after)[0] == "M" or _joins(ord(after)) or before == _ZERO_WIDTH_JOINER:
        return False
    if before == "\r" and after == "\n":
        return False
    # A virama ties the following letter to the syllable.
    if unicodedata.combining(before) == 9 and unicodedata.category(after)[0] == "L":
        return False
    if _regional(ord(after)):  # flags are pairs: count the ones before
        start = at
        while start and _regional(ord(text[start - 1])):
            start -= 1
        return (at - start) % 2 == 0
    return True


def boundary_at_or_before(text: str, position: int) -> int:
    """The last place up to ``position`` at which ``text`` can be cut without splitting what a
    reader sees as one character. A simplified form of the Unicode rules, see the README."""
    position = min(position, len(text))
    while 0 < position < len(text) and not _is_boundary(text, position):
        position -= 1
    return max(position, 0)


class PacedReveal:
    """``push`` what arrives, ``take`` what is to be added to the view, for one text.

    ``slowest`` and ``fastest`` are speeds in characters per second. A piece is spread over the time
    since the piece before, counted as at least ``shortest_span`` and at most ``longest_span``; the
    first one over ``first_span``. The speed rises above ``fastest`` when the backlog would
    otherwise take more than ``max_lag`` seconds. After :meth:`end` everything is shown within
    ``finish_within`` seconds. Until then the last character is held for ``settle`` seconds,
    because the next piece may still add marks to it.

    What was taken is always a beginning of the received text, and in the end all of it. Times never
    go backwards. Not thread-safe.
    """

    def __init__(
        self,
        *,
        slowest: float = 30.0,
        fastest: float = 300.0,
        shortest_span: float = 0.05,
        longest_span: float = 1.0,
        first_span: float = 0.3,
        max_lag: float = 1.5,
        finish_within: float = 0.5,
        settle: float = 0.1,
    ) -> None:
        if not 0 < slowest <= fastest:
            raise ValueError("0 < slowest <= fastest")
        if not 0 < shortest_span <= longest_span or not first_span > 0:
            raise ValueError("0 < shortest_span <= longest_span and first_span > 0")
        if not max_lag > 0 or not finish_within >= 0 or not settle >= 0:
            raise ValueError("max_lag > 0, finish_within >= 0 and settle >= 0")
        self._slowest, self._fastest = slowest, fastest
        self._shortest, self._longest, self._first = shortest_span, longest_span, first_span
        self._max_lag, self._finish_within, self._settle = max_lag, finish_within, settle
        self._text = ""
        self._shown = 0
        self._rate = slowest
        self._credit = 0.0  # characters earned by time and not yet shown
        self._at: float | None = None
        self._pushed_at: float | None = None
        self._deadline: float | None = None

    @property
    def shown(self) -> str:
        """What the view holds after everything taken so far."""
        return self._text[: self._shown]

    @property
    def received(self) -> str:
        return self._text

    @property
    def pending(self) -> int:
        """Characters received and not yet shown."""
        return len(self._text) - self._shown

    def push(self, text: str, now: float) -> None:
        """Append a piece."""
        if self._deadline is not None:
            raise RuntimeError("the text has ended")
        if not text:
            return
        self._earn(now)
        self._text += text
        self._pace(now)

    def correct(self, text: str, now: float) -> int | None:
        """Replace the whole received text by ``text``.

        If all that was shown is still there, the change is silent and ``None`` is returned. If not,
        the return value is the number of characters of the view that stay: cut it to that length.
        The rest of the new text follows through :meth:`take`. Allowed after :meth:`end` too.
        """
        self._earn(now)
        old = self._text
        same = 0
        while same < self._shown and same < len(text) and old[same] == text[same]:
            same += 1
        # The new text may tie a shown character to what now follows it.
        if same < self._shown:
            keep = boundary_at_or_before(text, same)
        else:
            keep = boundary_at_or_before(text, self._shown)
        self._text = text
        silent = keep == self._shown
        self._shown = keep
        if self._deadline is None:
            self._pace(now)
        return None if silent else keep

    def end(self, now: float) -> None:
        """No more pieces will come."""
        if self._deadline is None:
            self._earn(now)
            self._deadline = max(now, self._at or now) + self._finish_within
            if self._finish_within:
                self._rate = max(self._rate, self.pending / self._finish_within)

    def take(self, now: float) -> str:
        """The characters to add to the view at ``now``; perhaps none."""
        self._earn(now)
        if self._deadline is not None and now >= self._deadline:
            until = len(self._text)
        else:
            until = self._shown + int(self._credit + 1e-9)
            if self._deadline is None and self._holds(now):
                until = min(until, len(self._text) - 1)
            until = max(self._shown, boundary_at_or_before(self._text, until))
        new = self._text[self._shown : until]
        self._shown = until
        self._credit = max(0.0, self._credit - len(new)) if self.pending else 0.0
        return new

    def _holds(self, now: float) -> bool:
        """Whether the last character may still grow."""
        if not self._text:
            return False
        if self._text[-1] == _ZERO_WIDTH_JOINER:
            return True
        return self._pushed_at is not None and now < self._pushed_at + self._settle

    def _earn(self, now: float) -> None:
        if self._at is None:
            self._at = now
        elif now > self._at:
            if self.pending:
                self._credit += (now - self._at) * self._rate
            self._at = now

    def _pace(self, now: float) -> None:
        span = self._first
        if self._pushed_at is not None:
            span = min(max(now - self._pushed_at, self._shortest), self._longest)
        self._pushed_at = now
        backlog = self.pending
        rate = min(max(backlog / span, self._slowest), self._fastest)
        self._rate = max(rate, backlog / self._max_lag)
