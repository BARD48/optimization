"""Stop a text generator that has fallen into a loop.

A language or recognition model sometimes repeats the same passage until its length limit. Every
repeated piece costs as much as a useful one. The end of the text is therefore watched while it
arrives: once it consists of enough exact copies of one passage, reading can stop, and the text is
cut after the first copy.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

#: A long chunk is looked at in pieces of this size, so that no step has more work than another.
_PIECE = 1000


@dataclass(frozen=True)
class Loop:
    """From character ``start`` on, the text repeats every ``period`` characters."""

    start: int
    period: int


class RepetitionGuard:
    """Feed it the chunks of a growing text; it tells when the text has become periodic.

    A loop is a passage of at most ``max_period`` characters that ends the text ``min_repeats``
    times in a row or more and fills at least ``min_characters`` by doing so. Shorter repeats, such
    as a line of dashes or a few equal table rows, are left alone.
    """

    def __init__(
        self, *, max_period: int = 1000, min_characters: int = 400, min_repeats: int = 4
    ) -> None:
        if max_period < 1 or min_repeats < 2 or min_characters < min_repeats:
            raise ValueError(
                "max_period must be at least 1, min_repeats at least 2 and"
                " min_characters no less than min_repeats"
            )
        self._max_period = max_period
        self._min_characters = min_characters
        self._min_repeats = min_repeats
        #: So much of the end must recur one period earlier, whatever the period is.
        self._probe = min_characters - min_characters // min_repeats
        self._keep = max(min_repeats * max_period, min_characters) + _PIECE
        self._tail = ""
        #: Characters received so far.
        self.characters = 0
        #: The loop, once there is one.
        self.loop: Loop | None = None

    def feed(self, chunk: str) -> Loop | None:
        """Take the next chunk and return the loop, or ``None`` while there is none.

        The work for a chunk depends on its length and the limits, not on the text before it. Once
        a loop was found, the answer stays the same.
        """
        for at in range(0, len(chunk), _PIECE):
            if self.loop is not None:
                break
            piece = chunk[at : at + _PIECE]
            self.characters += len(piece)
            self._tail = (self._tail + piece)[-self._keep :]
            self.loop = self._find()
        return self.loop

    def _find(self) -> Loop | None:
        tail, size, probe = self._tail, len(self._tail), self._probe
        if size < self._min_characters:
            return None
        end = tail[-probe:]
        first = max(0, size - probe - self._max_period)
        at = tail.rfind(end, first, size - 1)
        while at >= 0:
            period = size - probe - at
            needed = max(self._min_repeats * period, self._min_characters)
            if needed <= size and tail[-needed:-period] == tail[period - needed :]:
                begin = size - needed
                while begin > 0 and tail[begin - 1] == tail[begin - 1 + period]:
                    begin -= 1
                return Loop(self.characters - size + begin, period)
            at = tail.rfind(end, first, at + probe - 1)
        return None


@dataclass(frozen=True)
class GuardedText:
    """What was kept, the loop that ended the reading if one did, and how much was read."""

    text: str
    loop: Loop | None
    characters_read: int


def read_until_loop(chunks: Iterable[str], guard: RepetitionGuard | None = None) -> GuardedText:
    """Join ``chunks`` until they end or begin to loop.

    After a loop, no further chunk is asked for and, if ``chunks`` is a generator, it is closed.
    The text before the loop is kept whole, followed by one copy of the repeated passage. An error
    in ``chunks`` is raised. ``guard`` must be new: it counts from the first character on.
    """
    guard = RepetitionGuard() if guard is None else guard
    if guard.characters:
        raise ValueError("the guard has already been used")
    parts: list[str] = []
    for chunk in chunks:
        parts.append(chunk)
        if guard.feed(chunk):
            close = getattr(chunks, "close", None)
            if close is not None:
                close()
            break
    text = "".join(parts)
    if guard.loop is None:
        return GuardedText(text, None, len(text))
    return GuardedText(text[: guard.loop.start + guard.loop.period], guard.loop, len(text))
