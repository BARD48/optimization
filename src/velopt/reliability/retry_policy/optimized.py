"""One policy for repeating calls that failed for a moment.

Retries help when an error is transient, and make things worse when it is not: layers multiply each
other's attempts, and clients that failed together come back together. This policy repeats only
errors that can pass, waits a random time, respects what the server asks for, and has a limit for
attempts, for time, for time-outs and for the share of retries among all calls.
"""

from __future__ import annotations

import asyncio
import random
import threading
import time
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from typing import TypeVar

T = TypeVar("T")

_inside_retry: ContextVar[bool] = ContextVar("inside_retry", default=False)


class Transient(Exception):
    """Raise this to say "try again", if known not before ``retry_after`` seconds."""

    def __init__(self, message: str = "", *, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class RetryBudget:
    """Limits retries to a share of all calls, for everybody who uses the same budget.

    Every call saves up ``share`` of a retry and every retry spends one; at most ``reserve`` can
    be saved, and that much is there at the start. While a dependency works, nobody notices. When
    it is down, the load on it grows by ``share`` and not by the number of attempts. Thread-safe.
    """

    def __init__(self, share: float = 0.1, *, reserve: float = 10.0) -> None:
        if not 0 <= share <= 1 or reserve < 0:
            raise ValueError("share must be between 0 and 1 and reserve not negative")
        self.share = share
        self.reserve = reserve
        self._saved = reserve
        self._lock = threading.Lock()

    def earn(self) -> None:
        """Called once for every call."""
        with self._lock:
            self._saved = min(self.reserve, self._saved + self.share)

    def spend(self) -> bool:
        """Whether one more retry is allowed; if so, it is paid for."""
        with self._lock:
            if self._saved < 1:
                return False
            self._saved -= 1
            return True


class Retry:
    """How often, how long and for which errors a call is repeated.

    ``attempts`` counts the first one. ``total`` is the time after which no new attempt begins.
    The wait before retry n is random between 0 and ``base * 2**(n - 1)``, at most ``cap``. An error
    with a ``retry_after`` attribute has that time added in front.

    ``transient`` are the errors worth repeating; everything else is permanent. ``timeouts`` are
    transient too, but each of them has already cost the full waiting time, so only
    ``timeout_retries`` of them are repeated.

    If a policy is used inside a call that another policy is repeating, the inner one makes a
    single attempt: one layer owns the retries. This is recognised within a task or thread, and in
    ``asyncio.to_thread``.

    The error that is raised in the end is the last one, unchanged except for a note that says why
    it was not repeated. A policy has no state and can be shared by threads and tasks.
    """

    def __init__(
        self,
        *,
        attempts: int = 4,
        total: float = 30.0,
        base: float = 0.2,
        cap: float = 10.0,
        transient: tuple[type[Exception], ...] = (Transient, ConnectionError),
        timeouts: tuple[type[Exception], ...] = (TimeoutError,),
        timeout_retries: int = 1,
        budget: RetryBudget | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], object] = time.sleep,
        uniform: Callable[[], float] = random.random,
    ) -> None:
        if attempts < 1 or timeout_retries < 0:
            raise ValueError("attempts must be at least 1 and timeout_retries not negative")
        if total <= 0 or base < 0 or cap < 0:
            raise ValueError("total must be positive, base and cap not negative")
        self.attempts = attempts
        self.total = total
        self.base = base
        self.cap = cap
        self.transient = transient
        self.timeouts = timeouts
        self.timeout_retries = timeout_retries
        self.budget = budget
        self._clock = clock
        self._sleep = sleep
        self._uniform = uniform

    def call(self, function: Callable[[], T], *, idempotent: bool) -> T:
        """Call ``function``. It is repeated only if you say that this is harmless.

        ``sleep`` may be the ``wait`` method of a ``threading.Event``: when the event is set, the
        waiting ends at once and the last error is raised.
        """
        run = _Run(self, idempotent)
        while True:
            token = _inside_retry.set(True)
            try:
                return function()
            except Exception as error:
                wait = run.wait_after(error)
                if wait is None or self._sleep(wait):
                    raise
            finally:
                _inside_retry.reset(token)

    async def acall(self, function: Callable[[], Awaitable[T]], *, idempotent: bool) -> T:
        """The same for a coroutine function. A cancellation passes at once, also while waiting."""
        run = _Run(self, idempotent)
        while True:
            token = _inside_retry.set(True)
            try:
                return await function()
            except Exception as error:
                wait = run.wait_after(error)
                if wait is None:
                    raise
            finally:
                _inside_retry.reset(token)
            await asyncio.sleep(wait)


class _Run:
    """What one call has used up so far."""

    def __init__(self, policy: Retry, idempotent: bool) -> None:
        self._policy = policy
        self._idempotent = idempotent
        self._nested = _inside_retry.get()
        self._start = policy._clock()
        self._failures = 0
        self._timeouts = 0
        if policy.budget is not None and not self._nested:
            policy.budget.earn()

    def wait_after(self, error: Exception) -> float | None:
        """How long to wait before the next attempt; ``None`` to give up."""
        policy = self._policy
        self._failures += 1
        timed_out = isinstance(error, policy.timeouts)
        self._timeouts += timed_out
        if not timed_out and not isinstance(error, policy.transient):
            return None  # permanent, and the error speaks for itself
        ceiling = min(policy.cap, policy.base * 2.0 ** min(self._failures - 1, 60))
        hint = getattr(error, "retry_after", None) or 0.0
        wait = max(0.0, hint) + policy._uniform() * ceiling
        reason = None
        if self._nested:
            reason = "an outer policy owns the retries"
        elif not self._idempotent:
            reason = "the call is not idempotent"
        elif self._failures >= policy.attempts:
            reason = f"{self._failures} attempts were made"
        elif timed_out and self._timeouts > policy.timeout_retries:
            reason = f"{self._timeouts} attempts timed out"
        elif policy._clock() - self._start + wait >= policy.total:
            reason = f"the next attempt would begin after the limit of {policy.total} s"
        elif policy.budget is not None and not policy.budget.spend():
            reason = "the retry budget is used up"
        if reason is not None:
            error.add_note(f"not retried: {reason}")
            return None
        return wait
