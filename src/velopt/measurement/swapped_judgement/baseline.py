"""The usual way: show the two outputs once and take the answer."""

from __future__ import annotations

from collections.abc import Iterable
from typing import TypeVar

from velopt.measurement.swapped_judgement.optimized import FIRST, SECOND, Judge

T = TypeVar("T")


def judge_once(pairs: Iterable[tuple[T, T]], judge: Judge[T]) -> list[str]:
    """``"a"``, ``"b"`` or ``"tie"`` for each pair, with a always shown first."""
    return [{FIRST: "a", SECOND: "b"}.get(judge(a, b), "tie") for a, b in pairs]
