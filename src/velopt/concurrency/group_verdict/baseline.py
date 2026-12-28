"""The usual way: the judge looks at every member."""

from __future__ import annotations

from collections.abc import Callable, Hashable
from typing import Generic, TypeVar

from velopt.concurrency.group_verdict.optimized import MemberVerdict

M = TypeVar("M", bound=Hashable)
V = TypeVar("V", bound=Hashable)


class JudgeAll(Generic[M, V]):
    """Every member once. It never makes a mistake that the judge does not make."""

    withdrawn = False

    def __init__(self) -> None:
        self._own: dict[M, V] = {}
        self.inherited: list[M] = []

    def decide(self, member: M, judge: Callable[[M], V]) -> MemberVerdict[V]:
        if member not in self._own:
            self._own[member] = judge(member)
        return MemberVerdict(self._own[member], True, "every member is judged")
