"""Decide when input that comes in bursts, without an end marker, is complete.

A short silence limit cuts the input off; a long one adds that delay to every answer. Here a short
pause only leads to a question to a cheap judge: does what arrived look complete? "Yes" closes the
input, though not before a minimum pause. "No" leaves it open, and after a longer pause the judge is
asked once more. A long silence limit and a hard maximum close it whatever the judge says, so a
slow, failing or absent judge only costs the gain.

A pure state machine: it never waits and reads no clock. Every time is passed in, in any unit, and
never goes backwards. The caller runs the judge.
"""

from __future__ import annotations

from collections.abc import Callable, Sized
from dataclasses import dataclass
from typing import Generic, TypeVar, cast

T = TypeVar("T")


@dataclass(frozen=True, eq=False)
class Question(Generic[T]):
    """Ask the judge whether ``pieces`` look complete and give the answer to ``answer``.

    ``pause`` is the number of the pause the question is about.
    """

    pieces: tuple[T, ...]
    pause: int


@dataclass(frozen=True)
class CompleteInput(Generic[T]):
    """A finished input. ``reason`` is ``judged``, ``quiet``, ``maximum`` or ``flush``."""

    pieces: tuple[T, ...]
    reason: str


def _length(piece: object) -> int:
    return len(cast(Sized, piece))


class EndOfInput(Generic[T]):
    """``add`` each piece, then ``poll`` whenever ``next_due`` is reached or an answer came.

    Times are counted from the last piece. ``quiet``: first question. ``minimum``: earliest close
    on a "yes". ``again``: second and last question of this pause. ``long_quiet``: close without a
    "yes". ``maximum``: close at the latest so long after the input reached ``min_size``, also when
    pieces keep coming. ``judge_limit``: a question without an answer for so long has failed.

    Input smaller than ``min_size`` (the sum of ``size(piece)``) is never closed by a timer or a
    judge; it waits for more or for :meth:`flush`. After ``failures`` failed questions in a row
    the judge is not asked for ``off_for``; one more failure after that switches it off again.

    Every piece is in exactly one :class:`CompleteInput`, in order. Not thread-safe.
    """

    def __init__(
        self,
        *,
        quiet: float = 0.3,
        minimum: float = 0.5,
        again: float = 1.2,
        long_quiet: float = 3.0,
        maximum: float = 30.0,
        judge_limit: float = 0.8,
        min_size: int = 1,
        size: Callable[[T], int] = _length,
        failures: int = 3,
        off_for: float = 60.0,
    ) -> None:
        if not 0 < quiet <= again <= long_quiet or not 0 <= minimum <= long_quiet:
            raise ValueError("0 < quiet <= again <= long_quiet and 0 <= minimum <= long_quiet")
        if not judge_limit > 0 or quiet + judge_limit > long_quiet:
            raise ValueError("judge_limit must be above 0 and end before long_quiet")
        if not maximum > 0 or min_size < 0 or failures < 1 or off_for < 0:
            raise ValueError("maximum > 0, min_size >= 0, failures >= 1 and off_for >= 0")
        self._quiet, self._minimum, self._again = quiet, minimum, again
        self._long, self._maximum, self._judge_limit = long_quiet, maximum, judge_limit
        self._min_size, self._size = min_size, size
        self._failures_allowed, self._off_for = failures, off_for
        self._failed = 0
        self._off_until = float("-inf")
        self._pause = 0
        self._reset()

    def _reset(self) -> None:
        self._pieces: list[T] = []
        self._total = 0
        self._last = 0.0
        self._began: float | None = None
        self._new_pause()

    def _new_pause(self) -> None:
        self._pause += 1
        self._open: Question[T] | None = None
        self._asked_at = 0.0
        self._asked = 0
        self._complete = False

    @property
    def held(self) -> int:
        """Pieces of the input that is still open."""
        return len(self._pieces)

    def judge_off(self, now: float) -> bool:
        return now < self._off_until

    def add(self, piece: T, now: float) -> None:
        """Take a piece. It ends the pause: an open question is void from now on."""
        self._expire(now)
        self._total += self._size(piece)
        self._pieces.append(piece)
        self._last = now
        if self._began is None and self._total >= self._min_size:
            self._began = now
        self._new_pause()

    def answer(self, question: Question[T], complete: bool | None, now: float) -> None:
        """The judge's verdict; ``None`` if it failed. A verdict on a question that is no longer
        open (new input, closed, too late) is ignored. Call :meth:`poll` afterwards."""
        self._expire(now)
        if question is not self._open:
            return
        self._open = None
        if complete is None:
            self._fail(now)
        else:
            self._failed = 0
            self._complete = complete is True

    def poll(self, now: float) -> CompleteInput[T] | Question[T] | None:
        """What is to be done at ``now``: close, ask the judge, or nothing."""
        self._expire(now)
        if self._began is None:
            return None
        if now >= self._began + self._maximum:
            return self._close("maximum")
        if self._complete and now >= self._last + self._minimum:
            return self._close("judged")
        if now >= self._last + self._long:
            return self._close("quiet")
        ask_at = self._ask_at()
        if ask_at is None or now < ask_at:
            return None
        self._asked += 1
        self._asked_at = now
        self._open = Question(tuple(self._pieces), self._pause)
        return self._open

    def next_due(self) -> float | None:
        """The next time at which :meth:`poll` has something to do, if nothing else happens."""
        if self._began is None:
            return None
        times = [self._began + self._maximum, self._last + self._long]
        if self._complete:
            times.append(self._last + self._minimum)
        elif self._open is not None:
            times.append(self._asked_at + self._judge_limit)
        elif (ask_at := self._ask_at()) is not None:
            times.append(ask_at)
        return min(times)

    def flush(self) -> CompleteInput[T] | None:
        """The source has ended: hand out what is held, however small."""
        return self._close("flush") if self._pieces else None

    def _ask_at(self) -> float | None:
        if self._complete or self._open is not None or self._asked >= 2:
            return None
        after = self._quiet if self._asked == 0 else self._again
        return max(self._last + after, self._off_until)

    def _expire(self, now: float) -> None:
        if self._open is not None and now >= self._asked_at + self._judge_limit:
            self._open = None
            self._fail(now)

    def _fail(self, now: float) -> None:
        self._failed += 1
        if self._failed >= self._failures_allowed:
            self._off_until = now + self._off_for

    def _close(self, reason: str) -> CompleteInput[T]:
        closed = CompleteInput(tuple(self._pieces), reason)
        self._reset()
        return closed
