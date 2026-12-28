"""Learn how many calls a service accepts in a window, instead of running into it every time.

A service refuses the calls above some number for each minute, and does not say which number. The
calls it accepted in a minute before it refused one are a good estimate. It is kept for the minutes
that follow, and now and then a slightly larger number is tried.
"""

from __future__ import annotations

import time
from collections import OrderedDict
from collections.abc import Callable, Hashable
from dataclasses import dataclass
from threading import Lock


@dataclass
class _Target:
    estimate: int
    window: int
    #: Whether a refusal has ever shown where the end is.
    known: bool = False
    #: Of this window: the estimate it began with, the calls that were let go and not refused,
    #: whether there was a refusal, and whether somebody had to wait.
    began_with: int = 0
    accepted: int = 0
    refused: bool = False
    held_back: bool = False
    #: Full windows without a refusal since the estimate last changed.
    quiet: int = 0
    closed_until: float = float("-inf")


class LearnedQuota:
    """An estimate for each target (a service, an account, a key), and a gate that keeps to it.

    Before each call use ``ask``, after each refusal ``refused``. The rules:

    - A refusal sets the estimate to the number of calls that were accepted in the same window. One
      window can lower it to half at most.
    - A refusal within ``edge`` (a share of the window) of its beginning or end teaches nothing: the
      service may have counted the call in the neighbouring window.
    - Until the first refusal the estimate doubles after each window in which somebody had to wait.
      Afterwards it grows by a twentieth, at least 1, after every ``patience`` windows that were
      used up completely and saw no refusal.
    - It never leaves the range from ``lowest`` to ``highest``.

    Windows begin at multiples of ``window`` on ``clock``: with the default, at full minutes. At
    most ``max_targets`` are remembered; the one not used for the longest time is forgotten first.
    Thread-safe, and never blocking.
    """

    def __init__(
        self,
        *,
        start: int = 10,
        lowest: int = 1,
        highest: int = 100_000,
        window: float = 60.0,
        reserve: float = 0.2,
        edge: float = 0.05,
        patience: int = 3,
        max_targets: int = 10_000,
        clock: Callable[[], float] = time.time,
    ) -> None:
        """``reserve`` is the share of the estimate that background callers leave to the others."""
        if not 1 <= lowest <= start <= highest:
            raise ValueError("1 <= lowest <= start <= highest must hold")
        if window <= 0 or not 0 <= reserve < 1 or not 0 <= edge < 0.5:
            raise ValueError("window > 0, 0 <= reserve < 1 and 0 <= edge < 0.5 must hold")
        if patience < 1 or max_targets < 1:
            raise ValueError("patience and max_targets must be at least 1")
        self._start, self._lowest, self._highest = start, lowest, highest
        self._window, self._reserve, self._edge = window, reserve, edge
        self._patience, self._max_targets = patience, max_targets
        self._clock = clock
        self._targets: OrderedDict[Hashable, _Target] = OrderedDict()
        self._lock = Lock()

    def ask(self, target: Hashable = None, *, background: bool = False) -> float:
        """Return 0 if a call may be sent now, which counts it, or the seconds to wait.

        Afterwards ask again: others may have been quicker. A background caller is let go only while
        more than the reserve is left, which is rounded down, so a tiny quota has none.
        """
        with self._lock:
            now = self._clock()
            state = self._state(target, now)
            if now < state.closed_until:
                state.held_back = True
                return state.closed_until - now
            room = state.estimate - (int(state.estimate * self._reserve) if background else 0)
            if state.accepted >= room:
                state.held_back = True
                return (state.window + 1) * self._window - now
            state.accepted += 1
            return 0.0

    def refused(self, target: Hashable = None, *, retry_after: float | None = None) -> None:
        """Report that the service refused a call because of its quota.

        The target is closed for ``retry_after`` seconds, or else until the next window; if this one
        has only just begun, for as long as its edge lasts. The refused call no longer counts.
        """
        with self._lock:
            now = self._clock()
            state = self._state(target, now)
            state.refused = True
            state.accepted = max(0, state.accepted - 1)
            passed = now / self._window - state.window
            if self._edge <= passed <= 1 - self._edge:
                least = max(self._lowest, state.began_with // 2)
                state.estimate = min(state.estimate, max(least, state.accepted))
                state.known, state.quiet = True, 0
            if retry_after is None:
                left = 1 - passed if passed >= self._edge else self._edge
                retry_after = left * self._window
            state.closed_until = max(state.closed_until, now + retry_after)

    def estimate(self, target: Hashable = None) -> int:
        """The number of calls a window is believed to hold."""
        with self._lock:
            return self._state(target, self._clock()).estimate

    def _state(self, target: Hashable, now: float) -> _Target:
        """The target's state, moved on to the window of this moment."""
        window = int(now // self._window)
        state = self._targets.get(target)
        if state is None:
            if len(self._targets) >= self._max_targets:
                self._targets.popitem(last=False)
            state = _Target(self._start, window, began_with=self._start)
            self._targets[target] = state
            return state
        self._targets.move_to_end(target)
        if window != state.window:
            if window < state.window:  # the clock was set back
                state.closed_until = now
            if not state.refused:
                self._grow(state)
            state.window, state.began_with, state.accepted = window, state.estimate, 0
            state.refused = state.held_back = False
        return state

    def _grow(self, state: _Target) -> None:
        if not state.known:
            if state.held_back:
                state.estimate = min(self._highest, state.estimate * 2)
        elif state.accepted >= state.estimate:
            state.quiet += 1
            if state.quiet >= self._patience:
                state.quiet = 0
                state.estimate = min(self._highest, state.estimate + max(1, state.estimate // 20))
