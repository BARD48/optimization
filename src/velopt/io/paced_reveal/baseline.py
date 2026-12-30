"""The usual way: show each piece when it arrives."""

from __future__ import annotations


class ShowAtOnce:
    """The same ``push``, ``take``, ``end``, ``shown`` and ``pending``, without pacing."""

    def __init__(self) -> None:
        self._text = ""
        self._shown = 0

    @property
    def shown(self) -> str:
        return self._text[: self._shown]

    @property
    def pending(self) -> int:
        return len(self._text) - self._shown

    def push(self, text: str, now: float) -> None:
        self._text += text

    def end(self, now: float) -> None:
        return None

    def take(self, now: float) -> str:
        new = self._text[self._shown :]
        self._shown = len(self._text)
        return new
