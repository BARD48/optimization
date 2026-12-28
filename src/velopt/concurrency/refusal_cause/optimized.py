"""Tells a limit on calls in a minute apart from a limit on calls at the same time.

Both arrive as the same refusal. Fewer parallel calls help only against the second; against the
first they waste capacity. Experience decides: if this many calls have been under way together
before and the service took all of them, their number cannot be the reason now.
"""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from threading import Lock
from typing import Literal

#: ``parallel``: too many calls at the same time. ``rate``: too many calls in a stretch of time.
RefusalCause = Literal["parallel", "rate"]


@dataclass(frozen=True, slots=True)
class _Group:
    """Calls that were under way together at the moment ``at``."""

    youngest: int
    size: int
    at: float


class WatchedCall:
    """One call. Report once what the service did; a call without a report proves nothing."""

    __slots__ = ("_judge", "_number", "together")

    def __init__(self, judge: RefusalJudge, number: int, together: int) -> None:
        self._judge = judge
        self._number = number
        #: How many calls were under way when this one was sent, itself included.
        self.together = together

    def answered(self) -> None:
        """The service took the call. For a long answer, say so at its beginning."""
        self._judge._answered(self._number)

    def refused(self, *, stated: RefusalCause | None = None) -> RefusalCause:
        """The service refused the call because of a limit. Returns which kind of limit it was.

        ``stated`` is what the service itself says, in a header or an error code. It always wins.
        """
        return self._judge._refused(self, stated)


class RefusalJudge:
    """Watches the calls to one service and finds the cause of each refusal.

    A number of parallel calls is proven when that many were under way at one moment and none of
    them was refused, failed or was given up. A refusal with no more calls than that is ``rate``:
    wait, but keep the limit on parallel calls. With more calls than proven it is ``parallel``:
    lower the limit. A proof counts for ``remember`` seconds, because services change their limits.

    Thread-safe and never waiting, so it can be used from an event loop as well.
    """

    def __init__(
        self, *, remember: float = 900.0, clock: Callable[[], float] = time.monotonic
    ) -> None:
        if not remember > 0:
            raise ValueError("remember must be above 0")
        self._remember, self._clock = remember, clock
        self._lock = Lock()
        self._last = 0
        self._under_way: set[int] = set()
        self._undecided: dict[int, None] = {}  # calls without a report, oldest first
        self._groups: deque[_Group] = deque()  # with undecided calls; sizes and ages rise together
        self._proofs: deque[tuple[int, float]] = deque()  # (size, at): sizes fall, times rise

    @property
    def under_way(self) -> int:
        """Calls that were sent, not refused, and have not ended."""
        return len(self._under_way)

    @property
    def proven(self) -> int:
        """The largest number of calls served together of late; 0 if nothing is known."""
        with self._lock:
            return self._largest_proof()

    @contextmanager
    def watch(self) -> Iterator[WatchedCall]:
        """Put the call to the service into the block, without the wait for a free slot."""
        with self._lock:
            self._last = number = self._last + 1
            self._under_way.add(number)
            self._undecided[number] = None
            self._note_group()
            call = WatchedCall(self, number, len(self._under_way))
        try:
            yield call
        finally:
            with self._lock:
                self._under_way.discard(number)
                if number in self._undecided:  # an error, a cancellation, or no report
                    self._not_taken(number)

    def _answered(self, number: int) -> None:
        with self._lock:
            self._require_undecided(number)
            del self._undecided[number]
            self._settle()

    def _refused(self, call: WatchedCall, stated: RefusalCause | None) -> RefusalCause:
        if stated not in (None, "parallel", "rate"):
            raise ValueError(f"stated must be 'parallel' or 'rate', not {stated!r}")
        with self._lock:
            self._require_undecided(call._number)
            self._under_way.discard(call._number)
            self._not_taken(call._number)
            cause = stated or ("rate" if call.together <= self._largest_proof() else "parallel")
            if cause == "parallel":  # a statement can contradict a proof, and it is newer
                while self._proofs and self._proofs[0][0] >= call.together:
                    self._proofs.popleft()
            return cause

    def _require_undecided(self, number: int) -> None:
        if number not in self._undecided:
            raise RuntimeError("this call has ended or was reported already")

    def _not_taken(self, number: int) -> None:
        """No group with this call proves anything. The calls that are left form a new one."""
        del self._undecided[number]
        while self._groups and self._groups[-1].youngest >= number:
            self._groups.pop()
        self._note_group()
        self._settle()

    def _note_group(self) -> None:
        size = len(self._under_way)
        # A group that is not larger than one before it is decided later and proves less.
        if size and (not self._groups or size > self._groups[-1].size):
            self._groups.append(_Group(self._last, size, self._clock()))

    def _settle(self) -> None:
        """Turn the groups whose calls have all been taken into proofs."""
        oldest = next(iter(self._undecided), self._last + 1)
        while self._groups and self._groups[0].youngest < oldest:
            group = self._groups.popleft()
            while self._proofs and self._proofs[-1][0] <= group.size:
                self._proofs.pop()
            self._proofs.append((group.size, group.at))

    def _largest_proof(self) -> int:
        oldest = self._clock() - self._remember
        while self._proofs and self._proofs[0][1] < oldest:
            self._proofs.popleft()
        return self._proofs[0][0] if self._proofs else 0
