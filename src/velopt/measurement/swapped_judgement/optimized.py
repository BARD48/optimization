"""Ask a judge twice, with the places swapped, and believe only an answer that holds both times.

A judge that reads two outputs side by side tends to favour one place, the first one or the last.
Asked once, in one order, that habit is counted as quality. Asked twice with the outputs swapped,
a preference for a place names different outputs and cancels out: a side wins only when both
verdicts name it.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Literal, TypeVar

T = TypeVar("T")

#: ``judge(left, right)`` answers about places, not about sides.
Judge = Callable[[T, T], str]
FIRST, SECOND, TIE = "first", "second", "tie"


@dataclass(frozen=True)
class PairVerdict:
    """``winner`` is ``"a"``, ``"b"``, ``"tie"`` or ``"undecided"``.

    ``disagreed`` says that the two verdicts were both valid and did not name the same, so the pair
    is a tie for that reason. ``failures`` holds what went wrong for an undecided pair.
    """

    winner: Literal["a", "b", "tie", "undecided"]
    disagreed: bool = False
    failures: tuple[str, ...] = ()


@dataclass(frozen=True)
class JudgeTally:
    """Counts over many pairs. ``disagreements`` are ties too."""

    wins_a: int
    wins_b: int
    ties: int
    disagreements: int
    undecided: int
    verdicts: tuple[PairVerdict, ...]


def judge_pair(a: T, b: T, judge: Judge[T]) -> PairVerdict:
    """Judge ``(a, b)`` and ``(b, a)``. The judge sees only the two outputs, never "a" or "b".

    It answers ``"first"``, ``"second"`` or ``"tie"``. If it raises an ``Exception`` or answers
    anything else, the pair is undecided, which is not a tie. Both orders are always asked, so the
    cost does not depend on the first answer. Cancellation and other ``BaseException`` pass through.
    """
    sides: list[str] = []
    failures: list[str] = []
    for left, right, names in ((a, b, ("a", "b")), (b, a, ("b", "a"))):
        try:
            answer = judge(left, right)
        except Exception as error:
            failures.append(f"{type(error).__name__}: {error}")
            continue
        if answer == TIE:
            sides.append("tie")
        elif answer in (FIRST, SECOND):
            sides.append(names[answer == SECOND])
        else:
            failures.append(f"not a verdict: {answer!r}")
    if failures:
        return PairVerdict("undecided", failures=tuple(failures))
    if sides[0] != sides[1]:
        return PairVerdict("tie", disagreed=True)
    return PairVerdict(sides[0])  # type: ignore[arg-type]


def judge_pairs(pairs: Iterable[tuple[T, T]], judge: Judge[T]) -> JudgeTally:
    """:func:`judge_pair` over ``pairs``, one after another, with the counts."""
    verdicts = tuple(judge_pair(a, b, judge) for a, b in pairs)
    winners = [verdict.winner for verdict in verdicts]
    return JudgeTally(
        wins_a=winners.count("a"),
        wins_b=winners.count("b"),
        ties=winners.count("tie"),
        disagreements=sum(verdict.disagreed for verdict in verdicts),
        undecided=winners.count("undecided"),
        verdicts=verdicts,
    )
