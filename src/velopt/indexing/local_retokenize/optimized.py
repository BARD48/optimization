"""Keep the tokens of a text current while it is edited, by scanning only around each edit."""

from __future__ import annotations

import re
from dataclasses import dataclass

Span = tuple[int, int]


@dataclass(frozen=True, slots=True)
class TokenChange:
    """An edit replaced ``removed`` tokens, from number ``index`` on, by the spans in ``added``.

    Apply it to anything kept per token: ``values[index : index + removed] = new_values``.
    """

    index: int
    removed: int
    added: tuple[Span, ...]


class TokenizedText:
    """A text together with the places of its tokens, the matches of ``pattern``.

    The result is always that of ``pattern.finditer`` over the whole text, provided the pattern
    keeps this contract:

    - A token depends only on the text from its first character on. No look-behind, no ``\\b``,
      no ``^``.
    - To find a token, the pattern looks at most ``reach`` characters past the token's end, also
      in attempts that fail. For ``\\w+`` that is 1: the character that ends the word.
    - A token is never empty (this is checked).

    Not safe for concurrent use without a lock.
    """

    def __init__(self, text: str, pattern: str | re.Pattern[str], *, reach: int = 1) -> None:
        if reach < 0:
            raise ValueError("reach must not be negative")
        self._pattern = re.compile(pattern)
        self._reach = reach
        self._text = ""
        # Tokens before the last edit are measured from the start of the text, those after it
        # from its end, nearest last. So an edit moves neither: no position has to be shifted.
        self._head: list[Span] = []
        self._tail: list[Span] = []
        self.edit(0, 0, text)

    @property
    def text(self) -> str:
        return self._text

    def __len__(self) -> int:
        """The number of tokens."""
        return len(self._head) + len(self._tail)

    def spans(self) -> list[Span]:
        """Start and end of every token."""
        length = len(self._text)
        return self._head + [(length - first, length - last) for first, last in self._tail[::-1]]

    def tokens(self) -> list[str]:
        """The text of every token."""
        return [self._text[first:last] for first, last in self.spans()]

    def edit(self, start: int, end: int, replacement: str) -> TokenChange:
        """Replace ``text[start:end]`` and return which tokens changed.

        Raises ``ValueError`` for places outside the text, and when the pattern matches an empty
        token; text and tokens are then as before.
        """
        length = len(self._text)
        if not 0 <= start <= end <= length:
            raise ValueError(f"{start} to {end} is not a part of a text of {length} characters")
        self._open_gap(start, length)
        text = self._text[:start] + replacement + self._text[end:]

        head, tail = self._head, self._tail
        keep = len(tail)
        while keep and length - tail[keep - 1][0] < end:
            keep -= 1  # it began inside the part that is replaced
        added: list[Span] = []
        for match in self._pattern.finditer(text, head[-1][1] if head else 0):
            first, last = match.span()
            if first == last:
                raise ValueError(f"the pattern matched an empty token at {first}")
            to_end = len(text) - first
            while keep and tail[keep - 1][0] > to_end:
                keep -= 1  # passed over: this token exists no more
            if keep and tail[keep - 1][0] == to_end:
                break  # an old token begins here, and all that follows is as it was
            added.append((first, last))
        else:
            keep = 0

        change = TokenChange(len(head), len(tail) - keep, tuple(added))
        del tail[keep:]
        head += added
        self._text = text
        return change

    def _open_gap(self, start: int, length: int) -> None:
        """Let ``_head`` hold exactly the tokens that an edit at ``start`` cannot change."""
        head, tail, reach = self._head, self._tail, self._reach
        while head and head[-1][1] + reach > start:
            first, last = head.pop()
            tail.append((length - first, length - last))
        while tail and length - tail[-1][1] + reach <= start:
            first, last = tail.pop()
            head.append((length - first, length - last))
