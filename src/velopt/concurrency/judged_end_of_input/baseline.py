"""The usual way: the input is complete after a fixed silence."""

from __future__ import annotations

from typing import Generic, TypeVar

from velopt.concurrency.judged_end_of_input.optimized import CompleteInput

T = TypeVar("T")


class SilenceLimit(Generic[T]):
    """The same ``add``, ``poll``, ``next_due`` and ``flush``, with one time limit and no judge."""

    def __init__(self, silence: float) -> None:
        if not silence > 0:
            raise ValueError("silence must be above 0")
        self._silence = silence
        self._pieces: list[T] = []
        self._last = 0.0

    def add(self, piece: T, now: float) -> None:
        self._pieces.append(piece)
        self._last = now

    def next_due(self) -> float | None:
        return self._last + self._silence if self._pieces else None

    def poll(self, now: float) -> CompleteInput[T] | None:
        if not self._pieces or now < self._last + self._silence:
            return None
        return self._close("quiet")

    def flush(self) -> CompleteInput[T] | None:
        return self._close("flush") if self._pieces else None

    def _close(self, reason: str) -> CompleteInput[T]:
        closed = CompleteInput(tuple(self._pieces), reason)
        self._pieces = []
        return closed
