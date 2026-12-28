"""The usual way: somebody guesses the quota once, and a refusal closes the gate for a while."""

from __future__ import annotations

import time
from collections.abc import Callable, Hashable


class GuessedQuota:
    """The same gate with a constant. Too low wastes the quota, too high is refused every time."""

    def __init__(
        self, guess: int = 30, *, window: float = 60.0, clock: Callable[[], float] = time.time
    ) -> None:
        self._guess, self._window, self._clock = guess, window, clock
        self._sent: dict[Hashable, tuple[int, int]] = {}
        self._closed_until: dict[Hashable, float] = {}

    def ask(self, target: Hashable = None, *, background: bool = False) -> float:
        now = self._clock()
        wait = self._closed_until.get(target, now) - now
        if wait > 0:
            return wait
        window = int(now // self._window)
        counted, sent = self._sent.get(target, (window, 0))
        sent = sent if counted == window else 0
        if sent >= self._guess:
            return (window + 1) * self._window - now
        self._sent[target] = window, sent + 1
        return 0.0

    def refused(self, target: Hashable = None, *, retry_after: float | None = None) -> None:
        now = self._clock()
        left = (now // self._window + 1) * self._window - now
        self._closed_until[target] = now + (left if retry_after is None else retry_after)
