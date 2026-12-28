"""The usual way: divide and check the whole text again at every step."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Generic, TypeVar

Verdict = TypeVar("Verdict")


def split_blocks(text: str) -> list[str]:
    """Paragraphs and fenced code blocks of a text, by the same rules, from its first line on."""
    *complete, rest = text.split("\n")
    blocks: list[list[str]] = [[]]
    fence = ""
    for line in complete:
        opening = re.fullmatch(r" {0,3}(`{3,}[^`]*|~{3,}.*)", line.rstrip("\r"))
        if fence:
            blocks[-1].append(line)
            closing = re.fullmatch(r" {0,3}(`{3,}|~{3,})\s*", line)
            if closing and closing[1][0] == fence[0] and len(closing[1]) >= len(fence):
                fence = ""
                blocks.append([])
        elif not line.strip():
            blocks.append([])
        elif opening:
            mark = opening[1][0]
            fence = opening[1][: len(opening[1]) - len(opening[1].lstrip(mark))]
            blocks.append([line])
        else:
            blocks[-1].append(line)
    blocks[-1].append(rest)
    joined = ["\n".join(lines).rstrip("\r\n") for lines in blocks]
    return [block for block in joined if block.strip()]


class BlockChecker(Generic[Verdict]):
    """The same interface. Nothing is remembered between two steps."""

    def __init__(self, check: Callable[[str], Verdict]) -> None:
        self._check = check
        self.checked_characters = 0

    def update(self, text: str) -> list[Verdict]:
        blocks = split_blocks(text)
        self.checked_characters += sum(map(len, blocks))
        return [self._check(block) for block in blocks]
