"""The usual way: collect the whole text, check it, then pass it on."""

from __future__ import annotations

import re

from velopt.io.hold_back.optimized import ForbiddenText


class CheckAtEnd:
    """Never releases anything before ``finish``."""

    def __init__(self, pattern: re.Pattern[str]) -> None:
        self._pattern = pattern
        self._parts: list[str] = []
        self.held = 0

    def feed(self, text: str) -> str:
        self._parts.append(text)
        self.held += len(text)
        return ""

    def finish(self) -> str:
        text = "".join(self._parts)
        match = self._pattern.search(text)
        if match is not None:
            raise ForbiddenText(match.group(), match.start(), text[: match.start()])
        self.held = 0
        return text
