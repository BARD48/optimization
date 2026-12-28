"""Judge a text that is still being written, without starting over at every step.

A text arrives in small pieces and is checked after each one. Checking all of it every time makes
the work grow with the square of its length. But a paragraph followed by a blank line, or a fenced
code block after its closing fence, cannot change any more. Its verdict is kept, and only the block
still open at the end is checked again.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Generic, TypeVar

Verdict = TypeVar("Verdict")

#: Up to three spaces, then three or more backticks (none after them) or tildes.
_FENCE = re.compile(r" {0,3}(?:(`{3,})[^`]*|(~{3,}).*)")


class BlockChecker(Generic[Verdict]):
    """Calls ``check(block)`` for the blocks of a growing text and returns all verdicts.

    Blocks are paragraphs, divided by blank lines, and fenced code, which may contain blank lines
    and may follow a paragraph directly. A block is handed over without the line ends behind it.
    Only a complete line, one with its line end, can divide blocks: until then ``check`` sees the
    line as part of the open block. ``check`` must depend on nothing but the block it is given.
    """

    def __init__(self, check: Callable[[str], Verdict]) -> None:
        self._check = check
        #: Characters handed to ``check`` so far, over all steps.
        self.checked_characters = 0
        #: How often a text did not continue the one before it.
        self.restarts = 0
        self._forget()

    def _forget(self) -> None:
        self._text = ""
        self._closed: list[Verdict] = []
        self._open: tuple[str, Verdict] | None = None
        self._start = 0  # where the open block begins
        self._line = 0  # where the first line not looked at begins
        self._fence = ""  # the opening fence, inside a fenced block

    def update(self, text: str) -> list[Verdict]:
        """Return the verdicts for all blocks of ``text``, the whole text so far, in order.

        If ``text`` does not begin with the text of the last call, everything is checked anew. An
        error in ``check`` is raised; the next call takes up the same block again.
        """
        if not text.startswith(self._text):
            self.restarts += 1
            self._forget()
        self._text = text
        while (end := text.find("\n", self._line)) >= 0:
            self._take_line(text[self._line : end], end + 1)
        return [*self._closed, *self._open_verdict()]

    def _take_line(self, line: str, following: int) -> None:
        if self._fence:
            if self._closes_fence(line):
                self._close(following)
                self._start, self._fence = following, ""
        elif not line.strip():
            self._close(self._line)
            self._start = following
        elif match := _FENCE.fullmatch(line.rstrip("\r")):
            self._close(self._line)
            self._start, self._fence = self._line, match[1] or match[2]
        self._line = following

    def _closes_fence(self, line: str) -> bool:
        sign = line.strip()
        indent = len(line) - len(line.lstrip(" "))
        return indent <= 3 and len(sign) >= len(self._fence) and not sign.strip(self._fence[0])

    def _close(self, end: int) -> None:
        """The open block, if there is one, ends at ``end`` and is checked for the last time."""
        if self._start < end:
            self._closed.append(self._judge(self._text[self._start : end].rstrip("\r\n")))
            self._open = None

    def _open_verdict(self) -> list[Verdict]:
        block = self._text[self._start :].rstrip("\r\n")
        return [self._judge(block)] if block.strip() else []

    def _judge(self, block: str) -> Verdict:
        if self._open is None or self._open[0] != block:
            self.checked_characters += len(block)
            self._open = block, self._check(block)
        return self._open[1]
