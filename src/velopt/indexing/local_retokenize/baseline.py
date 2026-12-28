"""The usual way: find all tokens again after every edit."""

from __future__ import annotations

import re


class Retokenized:
    """A text whose tokens are found from scratch after each edit."""

    def __init__(self, text: str, pattern: str | re.Pattern[str]) -> None:
        self._pattern = re.compile(pattern)
        self.text = text
        self._spans = self._scan()

    def _scan(self) -> list[tuple[int, int]]:
        return [match.span() for match in self._pattern.finditer(self.text)]

    def __len__(self) -> int:
        return len(self._spans)

    def spans(self) -> list[tuple[int, int]]:
        return self._spans

    def edit(self, start: int, end: int, replacement: str) -> None:
        self.text = self.text[:start] + replacement + self.text[end:]
        self._spans = self._scan()
