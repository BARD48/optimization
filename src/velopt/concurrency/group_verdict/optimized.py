"""Judge a sample of a group and let the others inherit the verdict, as long as that is justified.

Members of a group, files of one kind, rows of one source, are often all the same in the respect
that a slow judge has to decide. After enough equal verdicts the next one is hardly news. But it
has to be noticed when a group is not uniform after all, so some later members are still judged.
"""

from __future__ import annotations

import math
import random
from collections import Counter
from collections.abc import Callable, Hashable
from dataclasses import dataclass
from threading import Lock
from typing import Generic, TypeVar

M = TypeVar("M", bound=Hashable)
V = TypeVar("V", bound=Hashable)

_Z = 1.96  # two-sided 95 %, so the upper end alone is a little stricter


def most_dissent(dissenting: int, judged: int) -> float:
    """Upper end of the Wilson interval for the share of dissenting members in the whole group.

    With no dissent in ``n`` random members it is about ``3.84 / (n + 3.84)``; the well-known "rule
    of three" says ``3 / n``. It is an approximation, and too optimistic for fewer than ten members.
    """
    if not 0 <= dissenting <= judged:
        raise ValueError("0 <= dissenting <= judged must hold")
    if not judged:
        return 1.0
    share, square = dissenting / judged, _Z * _Z
    middle = share + square / (2 * judged)
    spread = _Z * math.sqrt(share * (1 - share) / judged + square / (4 * judged * judged))
    return min(1.0, (middle + spread) / (1 + square / judged))


@dataclass(frozen=True)
class MemberVerdict(Generic[V]):
    """``judged`` is true if the judge looked at this member, false if the group decided."""

    value: V
    judged: bool
    reason: str


class GroupVerdict(Generic[M, V]):
    """The verdicts for one group.

    The group decides for its members while all of this holds: at least ``sample`` members were
    judged, and :func:`most_dissent` of their verdicts is at most ``most_error``. Of the members for
    which it could decide, the share ``recheck`` is judged all the same. ``contradictions`` such
    verdicts in a row against the majority withdraw the group's verdict for good.

    A member that was judged keeps its own verdict, whatever the group says. ``inherited`` lists the
    members for which the group decided: judge them after a withdrawal.

    The bound assumes that the judged members are a random sample, so give the members in random
    order if their order may mean something. Thread-safe; the judge runs outside the lock.
    """

    def __init__(
        self,
        *,
        sample: int = 30,
        most_error: float = 0.1,
        recheck: float = 0.05,
        contradictions: int = 2,
        pick: Callable[[], float] = random.random,
    ) -> None:
        if sample < 1 or contradictions < 1:
            raise ValueError("sample and contradictions must be at least 1")
        if not 0 < most_error < 1 or not 0 < recheck <= 1:
            raise ValueError("0 < most_error < 1 and 0 < recheck <= 1 must hold")
        self._sample, self._most_error = sample, most_error
        self._recheck, self._contradictions, self._pick = recheck, contradictions, pick
        self._lock = Lock()
        self._own: dict[M, V] = {}
        self._inherited: dict[M, None] = {}
        self._counts: Counter[V] = Counter()
        self._agreeing = 0  # members whose own verdict is that of the majority
        self._bound = 1.0
        self._has_decided = False
        self._against = 0  # in a row
        self._withdrawn = False

    @property
    def withdrawn(self) -> bool:
        return self._withdrawn

    @property
    def inherited(self) -> list[M]:
        """The members for which the group decided and that were not judged since."""
        with self._lock:
            return list(self._inherited)

    def decide(self, member: M, judge: Callable[[M], V]) -> MemberVerdict[V]:
        """The verdict for a member, from the group or from ``judge(member)``."""
        return self.lookup(member) or self.record(member, judge(member))

    def lookup(self, member: M) -> MemberVerdict[V] | None:
        """A verdict without the judge, or ``None``: then judge the member and ``record`` it."""
        with self._lock:
            if member in self._own:
                return MemberVerdict(self._own[member], True, "judged before")
            if not self._decides() or self._pick() < self._recheck:
                return None
            self._inherited[member] = None
            value = self._counts.most_common(1)[0][0]
            reason = (
                f"{self._agreeing} of {len(self._own)} judged members agree; "
                f"at most {self._bound:.1%} may differ"
            )
        return MemberVerdict(value, False, reason)

    def record(self, member: M, value: V) -> MemberVerdict[V]:
        """Take in the judge's verdict. If the member has one already, that one stays."""
        with self._lock:
            if member in self._own:
                return MemberVerdict(self._own[member], True, "judged before")
            reason = "judged for the sample"
            if self._withdrawn:
                reason = "judged, because the verdict of the group was withdrawn"
            elif self._decides():
                reason = "judged as a check"
            if self._has_decided:
                majority = self._counts.most_common(1)[0][0]
                self._against = self._against + 1 if value != majority else 0
                self._withdrawn = self._withdrawn or self._against >= self._contradictions
            self._own[member] = value
            self._counts[value] += 1
            self._agreeing = max(self._agreeing, self._counts[value])
            judged = len(self._own)
            self._bound = most_dissent(judged - self._agreeing, judged)
            self._inherited.pop(member, None)
            self._has_decided = self._has_decided or self._decides()
        return MemberVerdict(value, True, reason)

    def _decides(self) -> bool:
        enough = len(self._own) >= self._sample and self._bound <= self._most_error
        return enough and not self._withdrawn
