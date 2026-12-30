"""Check a text while it streams, and hold back only the end that could still turn bad.

Text that must not contain something can be checked when it is complete, which delays all of it,
or chunk by chunk, which misses whatever is spread over two chunks. In between lies the exact
answer: a match of at most N characters cannot reach further back than N - 1 characters from the
end, so everything before that is safe to release now.
"""

from __future__ import annotations

import re
from collections.abc import Iterable


class ForbiddenText(ValueError):
    """The text holds something it must not. None of it was released.

    ``found`` is the match, ``position`` its place in the whole text, and ``clean`` the text
    before it that had not been released yet.
    """

    def __init__(self, found: str, position: int, clean: str) -> None:
        super().__init__(f"forbidden text at character {position}")
        self.found, self.position, self.clean = found, position, clean


class HoldBack:
    """Passes a text on in pieces, always at least ``longest - 1`` characters behind.

    ``pattern`` says what is forbidden. ``longest`` is a promise about it: no decision needs more
    than so many characters, the match itself and whatever it looks at before or after it. Every
    match is then found, wherever the chunks end, just as if the whole text were searched.

    One object per text, for one reader at a time.
    """

    def __init__(self, pattern: re.Pattern[str], longest: int) -> None:
        if longest < 1:
            raise ValueError("longest must be at least 1")
        if pattern.search("") is not None:
            raise ValueError("the pattern matches the empty text")
        self._pattern, self._longest = pattern, longest
        self._text = ""  # some released characters for looking back, then the held ones
        self._released = 0  # how many characters of _text are released
        self._dropped = 0  # how many characters came before _text
        self._over = False

    @classmethod
    def for_terms(cls, terms: Iterable[str], *, ignore_case: bool = False) -> HoldBack:
        """Forbid literal terms, for example secrets that must not leave the house."""
        ordered = sorted(set(terms), key=lambda term: (-len(term), term))
        if not ordered or not ordered[-1]:
            raise ValueError("at least one term is needed, and none may be empty")
        pattern = re.compile("|".join(map(re.escape, ordered)), re.IGNORECASE * ignore_case)
        return cls(pattern, len(ordered[0]))

    @property
    def held(self) -> int:
        """Characters taken in but not released yet."""
        return len(self._text) - self._released

    def feed(self, text: str) -> str:
        """Take the next piece; return what is safe to pass on now, perhaps nothing.

        Raises :class:`ForbiddenText`; the object cannot be used after that.
        """
        self._check()
        self._text += text
        return self._advance(len(self._text) - self._longest + 1)

    def finish(self) -> str:
        """Say that the text is complete; return the rest of it."""
        self._check()
        rest = self._advance(len(self._text))
        self._over = True
        return rest

    def _check(self) -> None:
        if self._over:
            raise RuntimeError("this text is finished")

    def _advance(self, until: int) -> str:
        """Release up to ``until``: any match that starts before it is complete and visible."""
        if until <= self._released:
            return ""
        match = self._pattern.search(self._text, self._released)
        if match is not None and match.start() < until:
            self._over = True
            clean = self._text[self._released : match.start()]
            raise ForbiddenText(match.group(), self._dropped + match.start(), clean)
        safe = self._text[self._released : until]
        cut = max(0, until - self._longest)
        self._text = self._text[cut:]
        self._released = until - cut
        self._dropped += cut
        return safe
