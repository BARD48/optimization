"""Find out which limit a service has: on calls at the same time, or on calls in a time window.

Both refuse with the same message. A burst that is refused looks like a limit on parallel calls,
and is often one on calls per minute. So every step starts after a quiet window, and a refused
burst is followed by a second one. If the limit is on parallel calls, the places are free again
and all of it passes. If it is on calls per minute, nothing does.
"""

from __future__ import annotations

import asyncio
import ipaddress
import time
from collections.abc import Awaitable, Callable, Iterator, Sequence
from dataclasses import dataclass
from typing import Literal, NamedTuple
from urllib.parse import urlsplit

Kind = Literal["parallel", "window", "none", "unclear"]
Scope = Literal["key", "shared"]
Wait = Literal["true", "too short", "longer than needed"]


class ProbeNotAllowed(PermissionError):
    """The target is not this machine, and nobody has said that it may be probed."""


@dataclass(frozen=True)
class Reply:
    """What a call came to. ``retry_after``: the wait in seconds that a refusal stated, if any."""

    accepted: bool
    retry_after: float | None = None


@dataclass(frozen=True)
class LimitReport:
    """``kind`` is the first limit that was met.

    ``parallel``: at most ``limit`` calls at once. ``window``: at most ``limit`` calls within the
    quiet window. ``none``: nothing was refused up to ``clean_parallel`` at once and
    ``clean_window`` in a window. ``unclear``: see ``reason``.

    ``scope``: ``key`` if a second key was still served, ``shared`` if not, ``None`` without one.
    ``wait``: whether the stated wait was ``true``, ``too short`` or ``longer than needed``;
    ``None`` if none was stated or it was not checked. ``calls`` is what the probe has spent.
    """

    kind: Kind
    limit: int | None
    scope: Scope | None
    stated_wait: float | None
    wait: Wait | None
    clean_parallel: int
    clean_window: int
    calls: int
    reason: str


#: ``call(target, key)`` makes one call and says how it was answered. Other errors it may raise.
Call = Callable[[str, str], Awaitable[Reply]]


def _is_this_machine(target: str) -> bool:
    """Only ``localhost`` and loopback addresses, and nothing that could hide another host."""
    try:
        parts = urlsplit(target if "//" in target else f"//{target}")
        if "@" in parts.netloc or "\\" in target or not parts.hostname:
            return False
        return parts.hostname == "localhost" or ipaddress.ip_address(parts.hostname).is_loopback
    except ValueError:
        return False


class _OutOfBudget(Exception):
    """The next step would cost more calls than are left."""


class _Row(NamedTuple):
    """Calls one after the other: how many passed, the first refusal, and how long it took."""

    passed: int
    refusal: Reply | None
    seconds: float


class _Probe:
    """Makes the calls, counts them, and keeps the pauses."""

    def __init__(
        self,
        call: Call,
        target: str,
        budget: int,
        quiet: float,
        clock: Callable[[], float],
        sleep: Callable[[float], Awaitable[None]],
    ) -> None:
        self._call, self._target, self._budget, self._quiet = call, target, budget, quiet
        self.clock, self.sleep, self.calls = clock, sleep, 0

    def reserve(self, count: int) -> None:
        if self.calls + count > self._budget:
            raise _OutOfBudget

    async def quieten(self) -> None:
        """Let everything earlier fall out of the service's window."""
        if self.calls:
            await self.sleep(self._quiet)

    async def together(self, keys: Sequence[str]) -> list[Reply]:
        """One call for each key at the same time. Waits for all, then raises the first error."""
        self.reserve(len(keys))
        self.calls += len(keys)
        calls = [self._call(self._target, key) for key in keys]
        replies = []
        for reply in await asyncio.gather(*calls, return_exceptions=True):
            if isinstance(reply, BaseException):
                raise reply
            replies.append(reply)
        return replies

    async def in_a_row(self, key: str, count: int, at_once: int = 1) -> _Row:
        """After a quiet window: ``count`` calls, ``at_once`` at a time, until one is refused."""
        await self.quieten()
        began, passed = self.clock(), 0
        while passed < count:
            replies = await self.together([key] * min(at_once, count - passed))
            passed += sum(reply.accepted for reply in replies)
            refusal = next((reply for reply in replies if not reply.accepted), None)
            if refusal:
                return _Row(passed, refusal, self.clock() - began)
        return _Row(passed, None, self.clock() - began)

    async def check_wait(self, key: str, stated: float) -> Wait:
        """Right after a refusal: ask in the middle of the stated wait, and at its end."""
        refused_at = self.clock()
        if stated > 0:
            await self.sleep(stated / 2)
            if (await self.together([key]))[0].accepted:
                return "longer than needed"
            await self.sleep(max(0.0, refused_at + stated - self.clock()))
        return "true" if (await self.together([key]))[0].accepted else "too short"


def _doubling(first: int, last: int) -> Iterator[int]:
    while first < last:
        yield first
        first *= 2
    yield last


async def probe_limits(
    call: Call,
    target: str,
    *,
    keys: Sequence[str] = ("probe",),
    quiet: float = 60.0,
    max_parallel: int = 32,
    max_window: int = 256,
    budget: int = 1000,
    allow_remote: bool = False,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> LimitReport:
    """Raise the load in steps until ``target`` refuses, and say what kind of limit that was.

    First 1, 2, 4 ... ``max_parallel`` calls at once, then doubled numbers of calls up to
    ``max_window`` in one window, no more at once than has been shown to pass. ``quiet`` is the
    pause in seconds before each step; it must be at least as long as the service's window.
    The probe stops at the first clear limit and never makes more than ``budget`` calls. With a
    second key it finds out whether each key has the limit for itself.

    ``call`` receives the target that was checked. Raises :class:`ProbeNotAllowed` unless the
    target is a loopback address or ``allow_remote=True``: ask the owner first. An exception of
    ``call`` ends the probe, after the calls beside it have ended. Cancelling cancels its calls.
    """
    if not keys or len(set(keys)) != len(keys):
        raise ValueError("keys must be different, and at least one")
    if max_parallel < 1 or max_window < 1 or budget < 1 or not quiet >= 0:
        raise ValueError("max_parallel, max_window and budget must be 1 or more, quiet 0 or more")
    if not allow_remote and not _is_this_machine(target):
        raise ProbeNotAllowed(f"{target} is not this machine; pass allow_remote=True if you may")

    probe = _Probe(call, target, budget, quiet, clock, sleep)
    key, other = keys[0], keys[1] if len(keys) > 1 else None
    clean_parallel = clean_window = 0

    def report(
        kind: Kind,
        reason: str,
        limit: int | None = None,
        scope: Scope | None = None,
        stated: float | None = None,
        wait: Wait | None = None,
    ) -> LimitReport:
        clean = (clean_parallel, clean_window)
        return LimitReport(kind, limit, scope, stated, wait, *clean, probe.calls, reason)

    async def explain_burst(at_once: int, replies: Sequence[Reply]) -> LimitReport:
        """Some of ``at_once`` calls together were refused. Send as many as passed once more."""
        nonlocal clean_window
        together = sum(reply.accepted for reply in replies)
        if not together:
            return report("unclear", f"of {at_once} calls at once none passed")
        again = sum(reply.accepted for reply in await probe.together([key] * together))
        if not again:
            return await explain_row(together, clean_parallel)
        if again < together:
            reason = f"at once {together} passed, then {again}: two limits, or a fast refill"
            return report("unclear", reason)
        # Or did the second burst fall into the next fixed window? Then this row will be refused.
        row = await probe.in_a_row(key, at_once)
        if row.passed <= together:
            return await explain_row(row.passed, clean_parallel)
        if row.seconds >= quiet > 0:
            return report("unclear", "calls are too slow to tell the two limits apart")
        clean_window = row.passed
        scope: Scope | None = None
        if other is not None and together:
            await probe.quieten()
            both = await probe.together([*[key] * together, other])
            scope = "key" if all(reply.accepted for reply in both) else "shared"
        stated = next((reply.retry_after for reply in replies if not reply.accepted), None)
        reason = f"of {at_once} at once {together} passed, and as many again right after them"
        return report("parallel", reason, together, scope, stated)

    async def explain_row(passed: int, at_once: int) -> LimitReport:
        """A row was refused after ``passed`` calls. Repeat it, and look at the refusal."""
        nonlocal clean_window
        # Twice as many: a row over the border of two fixed windows passes up to two limits.
        row = await probe.in_a_row(key, 2 * passed + 1, at_once)
        if row.refusal is None:
            return report("unclear", f"refused after {passed} calls, but not when it was repeated")
        limit, stated = min(passed, row.passed), row.refusal.retry_after
        clean_window = max(clean_window, limit)
        if stated is not None and stated > quiet:
            reason = f"the stated wait of {stated:g} s is longer than quiet: repeat with that"
            return report("unclear", reason, stated=stated)
        scope: Scope | None = None
        if other is not None:
            scope = "key" if (await probe.together([other]))[0].accepted else "shared"
        wait = None if stated is None else await probe.check_wait(key, stated)
        reason = f"calls in a row were refused after {limit}"
        return report("window", reason, limit, scope, stated, wait)

    try:
        for at_once in _doubling(1, max_parallel):
            probe.reserve(at_once)
            await probe.quieten()
            replies = await probe.together([key] * at_once)
            if not all(reply.accepted for reply in replies):
                if at_once == 1:
                    return report("unclear", "the very first call was refused")
                return await explain_burst(at_once, replies)
            clean_parallel = clean_window = at_once
        for count in _doubling(2 * clean_window, max_window) if clean_window < max_window else ():
            probe.reserve(count)
            row = await probe.in_a_row(key, count, clean_parallel)
            if row.refusal:
                return await explain_row(row.passed, clean_parallel)
            if row.seconds >= quiet > 0:
                return report("none", f"nothing was refused; {count} calls take longer than quiet")
            clean_window = count
    except _OutOfBudget:
        return report("unclear", "the budget does not allow the next step")
    return report("none", "nothing was refused")
