"""A yes-or-no decision in stages: a rule, memory, a cheap judge that may abstain, an expensive one.

The cheap judge gives a probability. It decides only when it is sure, outside of a band around the
middle, and leaves everything else to the expensive judge.
"""

from __future__ import annotations

import logging
from collections import OrderedDict
from collections.abc import Awaitable, Callable, Hashable
from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass
class StageCounts:
    """How many verdicts each stage gave."""

    rule: int = 0
    remembered: int = 0
    cheap: int = 0
    expensive: int = 0
    #: Errors of the cheap judge. Those items went to the expensive one.
    cheap_failed: int = 0


class Cascade(Generic[T]):
    """``await cascade.judge(item)`` returns a verdict from the first stage that has one.

    ``rule(item)`` is a plain function that returns ``True``, ``False``, or ``None`` for "cannot
    say". ``cheap(item)`` returns the probability of "yes": below ``band[0]`` means no, above
    ``band[1]`` means yes, and anything from one to the other means that it abstains.
    ``expensive(item)`` always decides. ``key(item)`` is what verdicts are remembered under; the
    item itself if it is not given. ``remember`` is the largest number of remembered verdicts; the
    least recently used one goes first.

    For one event loop; it is not thread-safe.
    """

    def __init__(
        self,
        expensive: Callable[[T], Awaitable[bool]],
        *,
        cheap: Callable[[T], Awaitable[float]] | None = None,
        band: tuple[float, float] = (0.1, 0.9),
        rule: Callable[[T], bool | None] | None = None,
        key: Callable[[T], Hashable] | None = None,
        remember: int = 10_000,
    ) -> None:
        if not 0 <= band[0] <= band[1] <= 1:
            raise ValueError("0 <= band[0] <= band[1] <= 1 must hold")
        if remember < 0:
            raise ValueError("remember must not be negative")
        self._expensive, self._cheap, self._rule = expensive, cheap, rule
        self._low, self._high = band
        self._key, self._size = key, remember
        self._verdicts: OrderedDict[Hashable, bool] = OrderedDict()
        self.counts = StageCounts()

    async def judge(self, item: T) -> bool:
        """The verdict on ``item``. An error of the expensive judge is raised and not remembered;
        one of the cheap judge is logged and counts as abstaining."""
        if self._rule is not None and (ruled := self._rule(item)) is not None:
            self.counts.rule += 1
            return ruled
        key: Hashable = item if self._key is None else self._key(item)
        if key in self._verdicts:
            self._verdicts.move_to_end(key)
            self.counts.remembered += 1
            return self._verdicts[key]
        verdict = await self._ask_cheap(item)
        if verdict is None:
            verdict = await self._expensive(item)
            self.counts.expensive += 1
        else:
            self.counts.cheap += 1
        if self._size:
            self._verdicts[key] = verdict
            self._verdicts.move_to_end(key)
            if len(self._verdicts) > self._size:
                self._verdicts.popitem(last=False)
        return verdict

    async def _ask_cheap(self, item: T) -> bool | None:
        if self._cheap is None:
            return None
        try:
            probability = await self._cheap(item)
        except Exception as error:
            self.counts.cheap_failed += 1
            logging.getLogger(__name__).warning("the cheap judge failed: %r", error)
            return None
        if probability < self._low:
            return False
        if probability > self._high:
            return True
        return None  # inside the band, on its edge, or not a number
